/* =====================================================================
   UNIFIED TOKENISED PAYMENTS - ONE CARD, ONE TOKEN, THREE CHANNELS
   SQL Server 2016+  (uses CREATE OR ALTER, CONCAT, CRYPT_GEN_RANDOM)

   Scenario
     One customer saves one bank card once. The card is replaced by one
     token. The same token is then used, without swiping the card, for:
       1. Grocery purchase in a shop      -> phone tap (NFC)      POS_NFC
       2. Cinema ticket booking online    -> saved card in app    ONLINE_CINEMA
       3. Toll charge at a toll plaza     -> FASTag (UHF RFID)    TOLL_RFID

   Security techniques used (the "algorithm")
     a. Tokenisation      : real card number (PAN) replaced by a random
                            16-digit token (CRYPT_GEN_RANDOM). PAN stored
                            only encrypted (AES-256 symmetric key).
     b. Card fingerprint  : SHA-256 of (secret pepper + PAN), so the same
                            card is detected without decrypting anything.
     c. Per-transaction   : every payment request carries a cryptogram =
        cryptogram          SHA-256(secret + payload), where payload holds
                            payer ref, merchant, channel, amount, a one-time
                            nonce and a UTC timestamp. Changing any field,
                            or replaying an old request, makes it fail.
                            Phone / app sign with the TOKEN secret.
                            A FASTag is passive and cannot sign, so the
                            toll plaza system signs with its MERCHANT secret.
     d. Replay protection : nonce stored once used; requests older than
                            5 minutes rejected.
     e. Channel binding   : token works only on channels enabled for it,
                            and only from the bound device / FASTag.
     f. Idempotency       : same bill / booking / tag-read sent twice is
                            charged once.
     g. Limits            : per-transaction limit per channel and one daily
                            limit across ALL channels (unified view).
     h. Double-entry      : every approved payment writes a debit and a
                            credit ledger line; reversals write the opposite.

   IMPORTANT (production notes)
     - In real card payments the card network's token service (Visa VTS,
       Mastercard MDES, RuPay) keeps the PAN vault. Merchants keep tokens
       only (RBI card-on-file rules). Storing PAN puts this DB in PCI DSS
       scope. Use this vault design only if you are the token provider.
     - SHA-256(secret + message) is a simplified keyed hash. In production
       compute HMAC-SHA256 inside an HSM / Azure Key Vault Managed HSM.
     - Daily limit below uses the UTC day.
   ===================================================================== */

---------------------------------------------------------------------------
-- 0. KEYS (run once). Replace the password with a strong one kept in a vault.
---------------------------------------------------------------------------
IF NOT EXISTS (SELECT 1 FROM sys.symmetric_keys WHERE name = '##MS_DatabaseMasterKey##')
    CREATE MASTER KEY ENCRYPTION BY PASSWORD = 'Replace_With_A_Strong_Password_From_Your_Vault!1';
GO
IF NOT EXISTS (SELECT 1 FROM sys.certificates WHERE name = 'PaymentVaultCert')
    CREATE CERTIFICATE PaymentVaultCert WITH SUBJECT = 'Payment token vault';
GO
IF NOT EXISTS (SELECT 1 FROM sys.symmetric_keys WHERE name = 'PaymentVaultKey')
    CREATE SYMMETRIC KEY PaymentVaultKey
        WITH ALGORITHM = AES_256
        ENCRYPTION BY CERTIFICATE PaymentVaultCert;
GO
IF SCHEMA_ID('pay') IS NULL EXEC('CREATE SCHEMA pay');
GO

---------------------------------------------------------------------------
-- 1. TABLES
---------------------------------------------------------------------------
CREATE TABLE pay.VaultSecret (
    SecretName   VARCHAR(40)     NOT NULL PRIMARY KEY,
    SecretValue  VARBINARY(256)  NOT NULL               -- encrypted
);

CREATE TABLE pay.Customer (
    CustomerId   INT IDENTITY PRIMARY KEY,
    FullName     NVARCHAR(100)   NOT NULL,
    MobileNo     VARCHAR(15)     NOT NULL,
    CreatedAt    DATETIME2       NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE pay.PaymentCard (
    CardId         INT IDENTITY PRIMARY KEY,
    CustomerId     INT             NOT NULL REFERENCES pay.Customer(CustomerId),
    PanEncrypted   VARBINARY(256)  NOT NULL,             -- AES-256
    PanFingerprint BINARY(32)      NOT NULL UNIQUE,      -- SHA-256(pepper+PAN)
    Last4          CHAR(4)         NOT NULL,
    ExpiryMonth    TINYINT         NOT NULL,
    ExpiryYear     SMALLINT        NOT NULL,
    CardNetwork    VARCHAR(20)     NOT NULL,
    CreatedAt      DATETIME2       NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE pay.PaymentToken (
    TokenId              INT IDENTITY PRIMARY KEY,
    CardId               INT            NOT NULL REFERENCES pay.PaymentCard(CardId),
    TokenValue           CHAR(16)       NOT NULL UNIQUE,
    TokenSecretEncrypted VARBINARY(256) NOT NULL,        -- signs cryptograms
    Status               VARCHAR(12)    NOT NULL DEFAULT 'ACTIVE'
                         CHECK (Status IN ('ACTIVE','SUSPENDED','DELETED')),
    ExpiresAt            DATETIME2      NOT NULL,
    DailyLimit           DECIMAL(12,2)  NOT NULL DEFAULT 50000,
    CreatedAt            DATETIME2      NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE pay.TokenChannel (
    TokenChannelId INT IDENTITY PRIMARY KEY,
    TokenId        INT           NOT NULL REFERENCES pay.PaymentToken(TokenId),
    ChannelCode    VARCHAR(20)   NOT NULL
                   CHECK (ChannelCode IN ('POS_NFC','ONLINE_CINEMA','TOLL_RFID')),
    DeviceRef      VARCHAR(64)   NULL,      -- phone wallet id / FASTag tag id
    PerTxnLimit    DECIMAL(12,2) NOT NULL,
    IsActive       BIT           NOT NULL DEFAULT 1,
    CONSTRAINT UQ_TokenChannel UNIQUE (TokenId, ChannelCode)
);
-- One active FASTag can belong to only one token
CREATE UNIQUE INDEX UX_TokenChannel_Tag
    ON pay.TokenChannel (DeviceRef)
    WHERE ChannelCode = 'TOLL_RFID' AND IsActive = 1;

CREATE TABLE pay.Merchant (
    MerchantId      INT IDENTITY PRIMARY KEY,
    MerchantCode    VARCHAR(20)    NOT NULL UNIQUE,
    MerchantName    NVARCHAR(100)  NOT NULL,
    Category        VARCHAR(20)    NOT NULL,             -- GROCERY / CINEMA / TOLL
    ChannelCode     VARCHAR(20)    NOT NULL,
    SecretEncrypted VARBINARY(256) NOT NULL,             -- signs toll requests
    IsActive        BIT            NOT NULL DEFAULT 1
);

CREATE TABLE pay.PaymentTransaction (
    TxnId          BIGINT IDENTITY PRIMARY KEY,
    TxnRef         UNIQUEIDENTIFIER NOT NULL UNIQUE,
    IdempotencyKey VARCHAR(80)      NOT NULL,
    TokenId        INT              NOT NULL REFERENCES pay.PaymentToken(TokenId),
    MerchantId     INT              NOT NULL REFERENCES pay.Merchant(MerchantId),
    ChannelCode    VARCHAR(20)      NOT NULL,
    Amount         DECIMAL(12,2)    NOT NULL CHECK (Amount > 0),
    Currency       CHAR(3)          NOT NULL DEFAULT 'INR',
    Status         VARCHAR(12)      NOT NULL CHECK (Status IN ('APPROVED','DECLINED','REVERSED')),
    DeclineReason  VARCHAR(100)     NULL,
    Details        NVARCHAR(400)    NULL,
    CreatedAt      DATETIME2        NOT NULL DEFAULT SYSUTCDATETIME(),
    ReversedAt     DATETIME2        NULL,
    ReversalReason NVARCHAR(200)    NULL,
    CONSTRAINT UQ_Txn_Idempotency UNIQUE (MerchantId, IdempotencyKey)
);
CREATE INDEX IX_Txn_Token_Date ON pay.PaymentTransaction (TokenId, CreatedAt) INCLUDE (Amount, Status);

CREATE TABLE pay.UsedNonce (
    TokenId  INT          NOT NULL,
    Nonce    VARCHAR(64)  NOT NULL,
    UsedAt   DATETIME2    NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT PK_UsedNonce PRIMARY KEY (TokenId, Nonce)
);

CREATE TABLE pay.LedgerEntry (
    EntryId   BIGINT IDENTITY PRIMARY KEY,
    TxnId     BIGINT        NOT NULL REFERENCES pay.PaymentTransaction(TxnId),
    Account   VARCHAR(40)   NOT NULL,
    Debit     DECIMAL(12,2) NOT NULL DEFAULT 0,
    Credit    DECIMAL(12,2) NOT NULL DEFAULT 0,
    CreatedAt DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE pay.AuditLog (
    AuditId   BIGINT IDENTITY PRIMARY KEY,
    EventType VARCHAR(40)    NOT NULL,
    Detail    NVARCHAR(400)  NULL,                  -- never put PAN here
    CreatedAt DATETIME2      NOT NULL DEFAULT SYSUTCDATETIME()
);
GO

-- Seed the PAN pepper (random, encrypted)
OPEN SYMMETRIC KEY PaymentVaultKey DECRYPTION BY CERTIFICATE PaymentVaultCert;
IF NOT EXISTS (SELECT 1 FROM pay.VaultSecret WHERE SecretName = 'PAN_PEPPER')
    INSERT pay.VaultSecret (SecretName, SecretValue)
    VALUES ('PAN_PEPPER', ENCRYPTBYKEY(KEY_GUID('PaymentVaultKey'), CRYPT_GEN_RANDOM(32)));
CLOSE SYMMETRIC KEY PaymentVaultKey;
GO

---------------------------------------------------------------------------
-- 2. HELPER FUNCTIONS
---------------------------------------------------------------------------
-- Luhn check for card numbers
CREATE OR ALTER FUNCTION pay.fn_LuhnValid (@Pan VARCHAR(19))
RETURNS BIT
AS
BEGIN
    IF @Pan IS NULL OR @Pan LIKE '%[^0-9]%' OR LEN(@Pan) NOT BETWEEN 12 AND 19
        RETURN 0;

    DECLARE @i INT = LEN(@Pan), @sum INT = 0, @d INT, @alt BIT = 0;
    WHILE @i > 0
    BEGIN
        SET @d = CAST(SUBSTRING(@Pan, @i, 1) AS INT);
        IF @alt = 1
        BEGIN
            SET @d = @d * 2;
            IF @d > 9 SET @d = @d - 9;
        END
        SET @sum += @d;
        SET @alt = 1 - @alt;
        SET @i -= 1;
    END
    RETURN CASE WHEN @sum % 10 = 0 THEN 1 ELSE 0 END;
END
GO

-- The exact text that is signed. Client and server MUST build it the same way.
-- PayerRef = token value (NFC, cinema) or FASTag tag id (toll).
CREATE OR ALTER FUNCTION pay.fn_BuildPayload
(
    @PayerRef     VARCHAR(64),
    @MerchantCode VARCHAR(20),
    @ChannelCode  VARCHAR(20),
    @Amount       DECIMAL(12,2),
    @Nonce        VARCHAR(64),
    @TsUtc        DATETIME2(0)
)
RETURNS VARCHAR(400)
AS
BEGIN
    RETURN CONCAT(@PayerRef, '|', @MerchantCode, '|', @ChannelCode, '|',
                  CONVERT(VARCHAR(20), @Amount), '|', @Nonce, '|',
                  CONVERT(VARCHAR(19), @TsUtc, 126));   -- yyyy-mm-ddThh:mi:ss
END
GO
/*  Matching C# (client side: phone wallet, cinema app, toll plaza server)

    var inv = CultureInfo.InvariantCulture;
    string payload = $"{payerRef}|{merchantCode}|{channel}|" +
                     $"{amount.ToString("0.00", inv)}|{nonce}|" +
                     $"{tsUtc.ToString("yyyy-MM-ddTHH:mm:ss", inv)}";
    byte[] data = secret.Concat(Encoding.ASCII.GetBytes(payload)).ToArray();
    byte[] cryptogram = SHA256.HashData(data);
*/

---------------------------------------------------------------------------
-- 3. MERCHANT REGISTRATION
---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE pay.usp_Merchant_Register
    @MerchantCode   VARCHAR(20),
    @MerchantName   NVARCHAR(100),
    @Category       VARCHAR(20),
    @ChannelCode    VARCHAR(20),
    @MerchantSecret VARBINARY(32) OUTPUT      -- give to merchant system securely, once
WITH EXECUTE AS OWNER
AS
BEGIN
    SET NOCOUNT ON; SET XACT_ABORT ON;

    IF @ChannelCode NOT IN ('POS_NFC','ONLINE_CINEMA','TOLL_RFID')
        THROW 50020, 'Unknown channel code.', 1;

    SET @MerchantSecret = CRYPT_GEN_RANDOM(32);

    OPEN SYMMETRIC KEY PaymentVaultKey DECRYPTION BY CERTIFICATE PaymentVaultCert;
    INSERT pay.Merchant (MerchantCode, MerchantName, Category, ChannelCode, SecretEncrypted)
    VALUES (@MerchantCode, @MerchantName, @Category, @ChannelCode,
            ENCRYPTBYKEY(KEY_GUID('PaymentVaultKey'), @MerchantSecret));
    CLOSE SYMMETRIC KEY PaymentVaultKey;

    INSERT pay.AuditLog (EventType, Detail) VALUES ('MERCHANT_REGISTERED', @MerchantCode);
END
GO

---------------------------------------------------------------------------
-- 4. TOKENISE A CARD (save card once -> one reusable token)
---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE pay.usp_Card_Tokenize
    @CustomerId  INT,
    @Pan         VARCHAR(19),
    @ExpiryMonth TINYINT,
    @ExpiryYear  SMALLINT,
    @CardNetwork VARCHAR(20),
    @TokenValue  CHAR(16)      OUTPUT,
    @TokenSecret VARBINARY(32) OUTPUT   -- NULL if an existing token is reused
WITH EXECUTE AS OWNER
AS
BEGIN
    SET NOCOUNT ON; SET XACT_ABORT ON;
    SET @TokenValue = NULL; SET @TokenSecret = NULL;

    IF pay.fn_LuhnValid(@Pan) = 0
        THROW 50001, 'Invalid card number.', 1;
    IF @ExpiryMonth NOT BETWEEN 1 AND 12
        THROW 50002, 'Invalid expiry month.', 1;
    IF EOMONTH(DATEFROMPARTS(@ExpiryYear, @ExpiryMonth, 1)) < CAST(SYSUTCDATETIME() AS DATE)
        THROW 50003, 'Card has expired.', 1;

    DECLARE @Pepper VARBINARY(64), @Fp BINARY(32), @CardId INT, @Owner INT, @Tries INT = 0,
            @TokenExpiry DATETIME2 = DATEADD(DAY, 1, CAST(EOMONTH(DATEFROMPARTS(@ExpiryYear, @ExpiryMonth, 1)) AS DATETIME2));

    BEGIN TRY
        OPEN SYMMETRIC KEY PaymentVaultKey DECRYPTION BY CERTIFICATE PaymentVaultCert;

        SELECT @Pepper = CONVERT(VARBINARY(64), DECRYPTBYKEY(SecretValue))
        FROM pay.VaultSecret WHERE SecretName = 'PAN_PEPPER';

        SET @Fp = HASHBYTES('SHA2_256', @Pepper + CONVERT(VARBINARY(19), @Pan));

        BEGIN TRAN;

        SELECT @CardId = CardId, @Owner = CustomerId
        FROM pay.PaymentCard WITH (UPDLOCK, HOLDLOCK)
        WHERE PanFingerprint = @Fp;

        IF @CardId IS NOT NULL AND @Owner <> @CustomerId
            THROW 50004, 'This card is registered to another customer.', 1;

        IF @CardId IS NULL
        BEGIN
            INSERT pay.PaymentCard (CustomerId, PanEncrypted, PanFingerprint, Last4,
                                    ExpiryMonth, ExpiryYear, CardNetwork)
            VALUES (@CustomerId, ENCRYPTBYKEY(KEY_GUID('PaymentVaultKey'), @Pan), @Fp,
                    RIGHT(@Pan, 4), @ExpiryMonth, @ExpiryYear, @CardNetwork);
            SET @CardId = SCOPE_IDENTITY();
        END

        -- Reuse the existing active token: one card -> one token for all channels
        SELECT @TokenValue = TokenValue
        FROM pay.PaymentToken
        WHERE CardId = @CardId AND Status = 'ACTIVE' AND ExpiresAt > SYSUTCDATETIME();

        IF @TokenValue IS NULL
        BEGIN
            WHILE @TokenValue IS NULL AND @Tries < 5
            BEGIN
                -- 16 digits starting with 9 so it never looks like a real card BIN
                SET @TokenValue = '9' + RIGHT('000000000000000' +
                    CAST((CAST(CRYPT_GEN_RANDOM(8) AS BIGINT) & 9223372036854775807)
                         % 1000000000000000 AS VARCHAR(15)), 15);
                IF EXISTS (SELECT 1 FROM pay.PaymentToken WHERE TokenValue = @TokenValue)
                    SET @TokenValue = NULL;
                SET @Tries += 1;
            END
            IF @TokenValue IS NULL THROW 50005, 'Could not generate a unique token.', 1;

            SET @TokenSecret = CRYPT_GEN_RANDOM(32);

            INSERT pay.PaymentToken (CardId, TokenValue, TokenSecretEncrypted, ExpiresAt)
            VALUES (@CardId, @TokenValue,
                    ENCRYPTBYKEY(KEY_GUID('PaymentVaultKey'), @TokenSecret), @TokenExpiry);

            INSERT pay.AuditLog (EventType, Detail)
            VALUES ('TOKEN_CREATED', CONCAT('CardId=', @CardId));
        END

        COMMIT;
        CLOSE SYMMETRIC KEY PaymentVaultKey;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK;
        IF EXISTS (SELECT 1 FROM sys.openkeys WHERE key_name = 'PaymentVaultKey')
            CLOSE SYMMETRIC KEY PaymentVaultKey;
        THROW;
    END CATCH
END
GO

---------------------------------------------------------------------------
-- 5. ENABLE THE TOKEN ON A CHANNEL (phone wallet, cinema app, FASTag)
---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE pay.usp_Token_BindChannel
    @TokenValue  CHAR(16),
    @ChannelCode VARCHAR(20),
    @DeviceRef   VARCHAR(64) = NULL,    -- wallet device id, or FASTag tag id
    @PerTxnLimit DECIMAL(12,2)
AS
BEGIN
    SET NOCOUNT ON; SET XACT_ABORT ON;

    DECLARE @TokenId INT;
    SELECT @TokenId = TokenId FROM pay.PaymentToken
    WHERE TokenValue = @TokenValue AND Status = 'ACTIVE';

    IF @TokenId IS NULL              THROW 50030, 'Token not found or not active.', 1;
    IF @ChannelCode = 'TOLL_RFID' AND @DeviceRef IS NULL
                                     THROW 50031, 'FASTag tag id is required for toll.', 1;
    IF @PerTxnLimit <= 0             THROW 50032, 'Limit must be greater than zero.', 1;

    BEGIN TRAN;
    UPDATE pay.TokenChannel WITH (UPDLOCK, HOLDLOCK)
       SET DeviceRef = @DeviceRef, PerTxnLimit = @PerTxnLimit, IsActive = 1
     WHERE TokenId = @TokenId AND ChannelCode = @ChannelCode;

    IF @@ROWCOUNT = 0
        INSERT pay.TokenChannel (TokenId, ChannelCode, DeviceRef, PerTxnLimit)
        VALUES (@TokenId, @ChannelCode, @DeviceRef, @PerTxnLimit);
    COMMIT;

    INSERT pay.AuditLog (EventType, Detail)
    VALUES ('CHANNEL_BOUND', CONCAT('TokenId=', @TokenId, ' Channel=', @ChannelCode));
END
GO

CREATE OR ALTER PROCEDURE pay.usp_Token_SetStatus
    @TokenValue CHAR(16),
    @NewStatus  VARCHAR(12)          -- ACTIVE / SUSPENDED / DELETED
AS
BEGIN
    SET NOCOUNT ON;
    UPDATE pay.PaymentToken SET Status = @NewStatus WHERE TokenValue = @TokenValue;
    IF @@ROWCOUNT = 0 THROW 50033, 'Token not found.', 1;
    INSERT pay.AuditLog (EventType, Detail) VALUES ('TOKEN_STATUS', @NewStatus);
END
GO

---------------------------------------------------------------------------
-- 6. CORE AUTHORISATION (shared by all three channels)
---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE pay.usp_Payment_Authorize
    @TokenValue      CHAR(16),
    @MerchantCode    VARCHAR(20),
    @ChannelCode     VARCHAR(20),
    @Amount          DECIMAL(12,2),
    @IdempotencyKey  VARCHAR(80),
    @Nonce           VARCHAR(64),
    @TxnTimestampUtc DATETIME2(0),
    @Cryptogram      VARBINARY(32),
    @DeviceRef       VARCHAR(64)   = NULL,
    @Details         NVARCHAR(400) = NULL,
    @TxnRef          UNIQUEIDENTIFIER OUTPUT,
    @Status          VARCHAR(12)      OUTPUT,
    @DeclineReason   VARCHAR(100)     OUTPUT
WITH EXECUTE AS OWNER
AS
BEGIN
    SET NOCOUNT ON; SET XACT_ABORT ON;
    SELECT @TxnRef = NULL, @Status = NULL, @DeclineReason = NULL;

    DECLARE @TokenId INT, @MerchantId INT, @MerchantChannel VARCHAR(20), @MerchantActive BIT,
            @TokenStatus VARCHAR(12), @TokenExpiry DATETIME2, @DailyLimit DECIMAL(12,2),
            @PerTxnLimit DECIMAL(12,2), @BoundDevice VARCHAR(64), @ChannelActive BIT,
            @Secret VARBINARY(64), @Expected VARBINARY(32), @SpentToday DECIMAL(14,2),
            @PayerRef VARCHAR(64), @TxnId BIGINT;

    IF @Amount IS NULL OR @Amount <= 0
    BEGIN
        SELECT @Status = 'DECLINED', @DeclineReason = 'INVALID_AMOUNT';
        RETURN 1;
    END

    -- (f) Idempotency: same request again -> return the first result
    SELECT @TxnRef = t.TxnRef, @Status = t.Status, @DeclineReason = t.DeclineReason
    FROM pay.PaymentTransaction t
    JOIN pay.Merchant m ON m.MerchantId = t.MerchantId
    WHERE m.MerchantCode = @MerchantCode AND t.IdempotencyKey = @IdempotencyKey;
    IF @TxnRef IS NOT NULL RETURN 0;

    SELECT @MerchantId = MerchantId, @MerchantChannel = ChannelCode, @MerchantActive = IsActive
    FROM pay.Merchant WHERE MerchantCode = @MerchantCode;

    SELECT @TokenId = TokenId FROM pay.PaymentToken WHERE TokenValue = @TokenValue;

    IF @MerchantId IS NULL OR @TokenId IS NULL
    BEGIN
        SET @Status = 'DECLINED';
        SET @DeclineReason = CASE WHEN @MerchantId IS NULL THEN 'UNKNOWN_MERCHANT' ELSE 'UNKNOWN_TOKEN' END;
        INSERT pay.AuditLog (EventType, Detail)
        VALUES ('AUTH_REJECTED', CONCAT(@DeclineReason, ' Merchant=', @MerchantCode));
        RETURN 1;
    END

    BEGIN TRY
        BEGIN TRAN;

        -- Lock the token row so two payments at the same moment cannot
        -- both slip under the daily limit.
        SELECT @TokenStatus = Status, @TokenExpiry = ExpiresAt, @DailyLimit = DailyLimit
        FROM pay.PaymentToken WITH (UPDLOCK, HOLDLOCK)
        WHERE TokenId = @TokenId;

        SELECT @PerTxnLimit = PerTxnLimit, @BoundDevice = DeviceRef, @ChannelActive = IsActive
        FROM pay.TokenChannel
        WHERE TokenId = @TokenId AND ChannelCode = @ChannelCode;

        IF @DeclineReason IS NULL AND (@MerchantActive = 0 OR @MerchantChannel <> @ChannelCode)
            SET @DeclineReason = 'MERCHANT_CHANNEL_MISMATCH';
        IF @DeclineReason IS NULL AND @TokenStatus <> 'ACTIVE'
            SET @DeclineReason = 'TOKEN_NOT_ACTIVE';
        IF @DeclineReason IS NULL AND @TokenExpiry <= SYSUTCDATETIME()
            SET @DeclineReason = 'TOKEN_EXPIRED';
        -- (e) channel binding
        IF @DeclineReason IS NULL AND ISNULL(@ChannelActive, 0) = 0
            SET @DeclineReason = 'CHANNEL_NOT_ENABLED';
        IF @DeclineReason IS NULL AND @BoundDevice IS NOT NULL AND ISNULL(@DeviceRef, '') <> @BoundDevice
            SET @DeclineReason = 'DEVICE_MISMATCH';
        -- (d) replay protection
        IF @DeclineReason IS NULL AND (@TxnTimestampUtc IS NULL
                OR ABS(DATEDIFF(SECOND, @TxnTimestampUtc, SYSUTCDATETIME())) > 300)
            SET @DeclineReason = 'STALE_REQUEST';
        IF @DeclineReason IS NULL AND (@Nonce IS NULL
                OR EXISTS (SELECT 1 FROM pay.UsedNonce WHERE TokenId = @TokenId AND Nonce = @Nonce))
            SET @DeclineReason = 'REPLAY_DETECTED';

        -- (c) cryptogram check
        IF @DeclineReason IS NULL
        BEGIN
            SET @PayerRef = CASE WHEN @ChannelCode = 'TOLL_RFID' THEN @DeviceRef ELSE @TokenValue END;

            OPEN SYMMETRIC KEY PaymentVaultKey DECRYPTION BY CERTIFICATE PaymentVaultCert;
            SELECT @Secret = CONVERT(VARBINARY(64), DECRYPTBYKEY(
                       CASE WHEN @ChannelCode = 'TOLL_RFID' THEN m.SecretEncrypted
                            ELSE tk.TokenSecretEncrypted END))
            FROM pay.PaymentToken tk
            CROSS JOIN pay.Merchant m
            WHERE tk.TokenId = @TokenId AND m.MerchantId = @MerchantId;
            CLOSE SYMMETRIC KEY PaymentVaultKey;

            SET @Expected = HASHBYTES('SHA2_256', @Secret + CONVERT(VARBINARY(400),
                pay.fn_BuildPayload(@PayerRef, @MerchantCode, @ChannelCode, @Amount, @Nonce, @TxnTimestampUtc)));

            IF @Cryptogram IS NULL OR @Secret IS NULL OR @Cryptogram <> @Expected
                SET @DeclineReason = 'INVALID_CRYPTOGRAM';
        END

        -- (g) limits
        IF @DeclineReason IS NULL AND @Amount > @PerTxnLimit
            SET @DeclineReason = 'PER_TXN_LIMIT_EXCEEDED';

        IF @DeclineReason IS NULL
        BEGIN
            SELECT @SpentToday = ISNULL(SUM(Amount), 0)
            FROM pay.PaymentTransaction
            WHERE TokenId = @TokenId AND Status = 'APPROVED'
              AND CreatedAt >= CAST(CAST(SYSUTCDATETIME() AS DATE) AS DATETIME2);

            IF @SpentToday + @Amount > @DailyLimit
                SET @DeclineReason = 'DAILY_LIMIT_EXCEEDED';
        END

        SET @Status = CASE WHEN @DeclineReason IS NULL THEN 'APPROVED' ELSE 'DECLINED' END;
        SET @TxnRef = NEWID();

        INSERT pay.PaymentTransaction (TxnRef, IdempotencyKey, TokenId, MerchantId, ChannelCode,
                                       Amount, Status, DeclineReason, Details)
        VALUES (@TxnRef, @IdempotencyKey, @TokenId, @MerchantId, @ChannelCode,
                @Amount, @Status, @DeclineReason, @Details);
        SET @TxnId = SCOPE_IDENTITY();

        IF @Status = 'APPROVED'
        BEGIN
            INSERT pay.UsedNonce (TokenId, Nonce) VALUES (@TokenId, @Nonce);

            -- (h) double-entry ledger
            INSERT pay.LedgerEntry (TxnId, Account, Debit, Credit)
            VALUES (@TxnId, CONCAT('CARD_TOKEN:', @TokenId),   @Amount, 0),
                   (@TxnId, CONCAT('MERCHANT:',   @MerchantId), 0,      @Amount);
        END

        COMMIT;
        RETURN CASE WHEN @Status = 'APPROVED' THEN 0 ELSE 1 END;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK;
        IF EXISTS (SELECT 1 FROM sys.openkeys WHERE key_name = 'PaymentVaultKey')
            CLOSE SYMMETRIC KEY PaymentVaultKey;

        -- Two identical requests at the same instant: return the one that won
        IF ERROR_NUMBER() IN (2601, 2627)
        BEGIN
            SELECT @TxnRef = TxnRef, @Status = Status, @DeclineReason = DeclineReason
            FROM pay.PaymentTransaction
            WHERE MerchantId = @MerchantId AND IdempotencyKey = @IdempotencyKey;
            IF @TxnRef IS NOT NULL RETURN 0;
        END;
        THROW;
    END CATCH
END
GO

---------------------------------------------------------------------------
-- 7. CHANNEL PROCEDURES
---------------------------------------------------------------------------

-- 7.1 Grocery in a shop: customer taps phone (NFC). Wallet signs with token secret.
CREATE OR ALTER PROCEDURE pay.usp_Pay_Grocery_InStore
    @TokenValue      CHAR(16),
    @MerchantCode    VARCHAR(20),
    @WalletDeviceId  VARCHAR(64),
    @PosTerminalId   VARCHAR(20),
    @BillNo          VARCHAR(40),
    @Amount          DECIMAL(12,2),
    @Nonce           VARCHAR(64),
    @TxnTimestampUtc DATETIME2(0),
    @Cryptogram      VARBINARY(32),
    @TxnRef          UNIQUEIDENTIFIER OUTPUT,
    @Status          VARCHAR(12)      OUTPUT,
    @DeclineReason   VARCHAR(100)     OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Key VARCHAR(80)      = CONCAT('POS-', @PosTerminalId, '-', @BillNo),
            @Det NVARCHAR(400)    = CONCAT(N'Grocery bill ', @BillNo, N', terminal ', @PosTerminalId);

    EXEC pay.usp_Payment_Authorize
         @TokenValue = @TokenValue, @MerchantCode = @MerchantCode, @ChannelCode = 'POS_NFC',
         @Amount = @Amount, @IdempotencyKey = @Key, @Nonce = @Nonce,
         @TxnTimestampUtc = @TxnTimestampUtc, @Cryptogram = @Cryptogram,
         @DeviceRef = @WalletDeviceId, @Details = @Det,
         @TxnRef = @TxnRef OUTPUT, @Status = @Status OUTPUT, @DeclineReason = @DeclineReason OUTPUT;
END
GO

-- 7.2 Cinema ticket online: saved token in the app. App signs with token secret.
CREATE OR ALTER PROCEDURE pay.usp_Pay_Cinema_Ticket
    @TokenValue      CHAR(16),
    @MerchantCode    VARCHAR(20),
    @BookingId       VARCHAR(40),
    @ShowId          VARCHAR(40),
    @Seats           VARCHAR(100),
    @Amount          DECIMAL(12,2),
    @Nonce           VARCHAR(64),
    @TxnTimestampUtc DATETIME2(0),
    @Cryptogram      VARBINARY(32),
    @TxnRef          UNIQUEIDENTIFIER OUTPUT,
    @Status          VARCHAR(12)      OUTPUT,
    @DeclineReason   VARCHAR(100)     OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Key VARCHAR(80)   = CONCAT('BOOK-', @BookingId),
            @Det NVARCHAR(400) = CONCAT(N'Cinema booking ', @BookingId, N', show ', @ShowId, N', seats ', @Seats);

    EXEC pay.usp_Payment_Authorize
         @TokenValue = @TokenValue, @MerchantCode = @MerchantCode, @ChannelCode = 'ONLINE_CINEMA',
         @Amount = @Amount, @IdempotencyKey = @Key, @Nonce = @Nonce,
         @TxnTimestampUtc = @TxnTimestampUtc, @Cryptogram = @Cryptogram,
         @DeviceRef = NULL, @Details = @Det,
         @TxnRef = @TxnRef OUTPUT, @Status = @Status OUTPUT, @DeclineReason = @DeclineReason OUTPUT;
END
GO

-- 7.3 Toll: plaza reader reads the FASTag. Plaza server signs with its merchant secret.
CREATE OR ALTER PROCEDURE pay.usp_Pay_Toll
    @TagId           VARCHAR(64),
    @PlazaCode       VARCHAR(20),
    @LaneNo          VARCHAR(10),
    @VehicleNo       VARCHAR(20),
    @ReadId          VARCHAR(40),      -- unique id of this tag read from the reader
    @Amount          DECIMAL(12,2),
    @Nonce           VARCHAR(64),
    @TxnTimestampUtc DATETIME2(0),
    @Cryptogram      VARBINARY(32),
    @TxnRef          UNIQUEIDENTIFIER OUTPUT,
    @Status          VARCHAR(12)      OUTPUT,
    @DeclineReason   VARCHAR(100)     OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    SELECT @TxnRef = NULL, @Status = NULL, @DeclineReason = NULL;

    DECLARE @TokenValue CHAR(16), @TokenId INT;

    SELECT @TokenValue = t.TokenValue, @TokenId = t.TokenId
    FROM pay.TokenChannel c
    JOIN pay.PaymentToken t ON t.TokenId = c.TokenId
    WHERE c.ChannelCode = 'TOLL_RFID' AND c.DeviceRef = @TagId AND c.IsActive = 1;

    IF @TokenValue IS NULL
    BEGIN
        SELECT @Status = 'DECLINED', @DeclineReason = 'UNKNOWN_OR_INACTIVE_TAG';
        INSERT pay.AuditLog (EventType, Detail)
        VALUES ('TOLL_REJECTED', CONCAT('Plaza=', @PlazaCode, ' Lane=', @LaneNo));
        RETURN 1;
    END

    -- Same vehicle, same plaza, within 5 minutes, different read id -> double read
    IF EXISTS (SELECT 1
               FROM pay.PaymentTransaction p
               JOIN pay.Merchant m ON m.MerchantId = p.MerchantId
               WHERE p.TokenId = @TokenId AND m.MerchantCode = @PlazaCode
                 AND p.Status = 'APPROVED'
                 AND p.IdempotencyKey <> CONCAT('TOLL-', @ReadId)
                 AND p.CreatedAt >= DATEADD(MINUTE, -5, SYSUTCDATETIME()))
    BEGIN
        SELECT @Status = 'DECLINED', @DeclineReason = 'DUPLICATE_PASS';
        RETURN 1;
    END

    DECLARE @Key VARCHAR(80)   = CONCAT('TOLL-', @ReadId),
            @Det NVARCHAR(400) = CONCAT(N'Toll plaza ', @PlazaCode, N', lane ', @LaneNo, N', vehicle ', @VehicleNo);

    EXEC pay.usp_Payment_Authorize
         @TokenValue = @TokenValue, @MerchantCode = @PlazaCode, @ChannelCode = 'TOLL_RFID',
         @Amount = @Amount, @IdempotencyKey = @Key, @Nonce = @Nonce,
         @TxnTimestampUtc = @TxnTimestampUtc, @Cryptogram = @Cryptogram,
         @DeviceRef = @TagId, @Details = @Det,
         @TxnRef = @TxnRef OUTPUT, @Status = @Status OUTPUT, @DeclineReason = @DeclineReason OUTPUT;
END
GO

---------------------------------------------------------------------------
-- 8. REVERSAL (cinema cancellation, wrong toll charge, shop refund)
---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE pay.usp_Payment_Reverse
    @TxnRef UNIQUEIDENTIFIER,
    @Reason NVARCHAR(200)
AS
BEGIN
    SET NOCOUNT ON; SET XACT_ABORT ON;
    DECLARE @TxnId BIGINT, @Amount DECIMAL(12,2), @TokenId INT, @MerchantId INT;

    BEGIN TRAN;
    SELECT @TxnId = TxnId, @Amount = Amount, @TokenId = TokenId, @MerchantId = MerchantId
    FROM pay.PaymentTransaction WITH (UPDLOCK, HOLDLOCK)
    WHERE TxnRef = @TxnRef AND Status = 'APPROVED';

    IF @TxnId IS NULL
    BEGIN
        ROLLBACK;
        THROW 50040, 'Transaction not found or not in APPROVED state.', 1;
    END

    UPDATE pay.PaymentTransaction
       SET Status = 'REVERSED', ReversedAt = SYSUTCDATETIME(), ReversalReason = @Reason
     WHERE TxnId = @TxnId;

    INSERT pay.LedgerEntry (TxnId, Account, Debit, Credit)
    VALUES (@TxnId, CONCAT('MERCHANT:',   @MerchantId), @Amount, 0),
           (@TxnId, CONCAT('CARD_TOKEN:', @TokenId),    0,       @Amount);
    COMMIT;

    INSERT pay.AuditLog (EventType, Detail) VALUES ('TXN_REVERSED', CONVERT(NVARCHAR(36), @TxnRef));
END
GO

---------------------------------------------------------------------------
-- 9. UNIFIED STATEMENT (all channels, one view)
---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE pay.usp_Customer_UnifiedStatement
    @CustomerId INT,
    @FromUtc    DATETIME2,
    @ToUtc      DATETIME2
AS
BEGIN
    SET NOCOUNT ON;

    SELECT t.CreatedAt, m.Category, m.MerchantName, t.ChannelCode,
           c.CardNetwork, CONCAT('XXXX-', c.Last4) AS Card,
           t.Amount, t.Currency, t.Status, t.DeclineReason, t.Details, t.TxnRef
    FROM pay.PaymentTransaction t
    JOIN pay.PaymentToken tk ON tk.TokenId = t.TokenId
    JOIN pay.PaymentCard  c  ON c.CardId   = tk.CardId
    JOIN pay.Merchant     m  ON m.MerchantId = t.MerchantId
    WHERE c.CustomerId = @CustomerId
      AND t.CreatedAt >= @FromUtc AND t.CreatedAt < @ToUtc
    ORDER BY t.CreatedAt;

    SELECT m.Category, COUNT(*) AS Payments, SUM(t.Amount) AS TotalSpent
    FROM pay.PaymentTransaction t
    JOIN pay.PaymentToken tk ON tk.TokenId = t.TokenId
    JOIN pay.PaymentCard  c  ON c.CardId   = tk.CardId
    JOIN pay.Merchant     m  ON m.MerchantId = t.MerchantId
    WHERE c.CustomerId = @CustomerId AND t.Status = 'APPROVED'
      AND t.CreatedAt >= @FromUtc AND t.CreatedAt < @ToUtc
    GROUP BY m.Category;
END
GO

---------------------------------------------------------------------------
-- 10. DEV / TEST ONLY: builds a cryptogram the way a phone, app or plaza would.
--     DROP THIS IN PRODUCTION. Clients compute it themselves (see C# above).
---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE pay.usp_Dev_MakeCryptogram
    @PayerRef     VARCHAR(64),       -- token value, or FASTag id for toll
    @MerchantCode VARCHAR(20),
    @ChannelCode  VARCHAR(20),
    @Amount       DECIMAL(12,2),
    @Nonce        VARCHAR(64),
    @TsUtc        DATETIME2(0),
    @Cryptogram   VARBINARY(32) OUTPUT
WITH EXECUTE AS OWNER
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Secret VARBINARY(64);

    OPEN SYMMETRIC KEY PaymentVaultKey DECRYPTION BY CERTIFICATE PaymentVaultCert;
    IF @ChannelCode = 'TOLL_RFID'
        SELECT @Secret = CONVERT(VARBINARY(64), DECRYPTBYKEY(SecretEncrypted))
        FROM pay.Merchant WHERE MerchantCode = @MerchantCode;
    ELSE
        SELECT @Secret = CONVERT(VARBINARY(64), DECRYPTBYKEY(TokenSecretEncrypted))
        FROM pay.PaymentToken WHERE TokenValue = @PayerRef;
    CLOSE SYMMETRIC KEY PaymentVaultKey;

    SET @Cryptogram = HASHBYTES('SHA2_256', @Secret + CONVERT(VARBINARY(400),
        pay.fn_BuildPayload(@PayerRef, @MerchantCode, @ChannelCode, @Amount, @Nonce, @TsUtc)));
END
GO

---------------------------------------------------------------------------
-- 11. PERMISSIONS: the application can only run procedures, never touch tables
---------------------------------------------------------------------------
IF DATABASE_PRINCIPAL_ID('payments_app') IS NULL CREATE ROLE payments_app;
GRANT EXECUTE ON SCHEMA::pay TO payments_app;
DENY  SELECT, INSERT, UPDATE, DELETE ON SCHEMA::pay TO payments_app;
DENY  EXECUTE ON pay.usp_Dev_MakeCryptogram TO payments_app;
GO

---------------------------------------------------------------------------
-- 12. END-TO-END DEMO: one card -> one token -> grocery, cinema, toll
--     Uses the standard test card 4111111111111111 (not a real card).
---------------------------------------------------------------------------
DECLARE @CustId INT, @s1 VARBINARY(32), @s2 VARBINARY(32), @s3 VARBINARY(32),
        @Token CHAR(16), @TokSecret VARBINARY(32);

INSERT pay.Customer (FullName, MobileNo) VALUES (N'Demo Customer', '9000000000');
SET @CustId = SCOPE_IDENTITY();

EXEC pay.usp_Merchant_Register 'GROC001', N'FreshMart Whitefield',           'GROCERY', 'POS_NFC',       @s1 OUTPUT;
EXEC pay.usp_Merchant_Register 'CINE001', N'City Cinemas Online',            'CINEMA',  'ONLINE_CINEMA', @s2 OUTPUT;
EXEC pay.usp_Merchant_Register 'TOLL001', N'Bengaluru-Mysuru Expressway Plaza','TOLL',  'TOLL_RFID',     @s3 OUTPUT;

-- Save card once
EXEC pay.usp_Card_Tokenize @CustId, '4111111111111111', 12, 2029, 'VISA', @Token OUTPUT, @TokSecret OUTPUT;

-- Enable the SAME token on three channels
EXEC pay.usp_Token_BindChannel @Token, 'POS_NFC',       'PHONE-ABC123',             5000;
EXEC pay.usp_Token_BindChannel @Token, 'ONLINE_CINEMA', NULL,                       2000;
EXEC pay.usp_Token_BindChannel @Token, 'TOLL_RFID',     '34161FA820328E4000000001', 1000;

DECLARE @Ts DATETIME2(0), @Nonce VARCHAR(64), @Crypt VARBINARY(32),
        @Ref UNIQUEIDENTIFIER, @St VARCHAR(12), @Why VARCHAR(100);

-- 1. Grocery: tap phone at the shop
SELECT @Ts = SYSUTCDATETIME(), @Nonce = CONVERT(VARCHAR(64), NEWID());
EXEC pay.usp_Dev_MakeCryptogram @Token, 'GROC001', 'POS_NFC', 1250.50, @Nonce, @Ts, @Crypt OUTPUT;
EXEC pay.usp_Pay_Grocery_InStore @Token, 'GROC001', 'PHONE-ABC123', 'T01', 'B-1001',
     1250.50, @Nonce, @Ts, @Crypt, @Ref OUTPUT, @St OUTPUT, @Why OUTPUT;
SELECT 'Grocery' AS Channel, @St AS Status, @Why AS Reason, @Ref AS TxnRef;

-- 2. Cinema: pay with saved token in the app
SELECT @Ts = SYSUTCDATETIME(), @Nonce = CONVERT(VARCHAR(64), NEWID());
EXEC pay.usp_Dev_MakeCryptogram @Token, 'CINE001', 'ONLINE_CINEMA', 480.00, @Nonce, @Ts, @Crypt OUTPUT;
EXEC pay.usp_Pay_Cinema_Ticket @Token, 'CINE001', 'BK-77001', 'SHOW-2130', 'F11,F12',
     480.00, @Nonce, @Ts, @Crypt, @Ref OUTPUT, @St OUTPUT, @Why OUTPUT;
SELECT 'Cinema' AS Channel, @St AS Status, @Why AS Reason, @Ref AS TxnRef;

-- 3. Toll: FASTag read at the plaza (plaza signs the request)
SELECT @Ts = SYSUTCDATETIME(), @Nonce = CONVERT(VARCHAR(64), NEWID());
EXEC pay.usp_Dev_MakeCryptogram '34161FA820328E4000000001', 'TOLL001', 'TOLL_RFID', 320.00, @Nonce, @Ts, @Crypt OUTPUT;
EXEC pay.usp_Pay_Toll '34161FA820328E4000000001', 'TOLL001', 'L04', 'KA01AB1234', 'READ-900001',
     320.00, @Nonce, @Ts, @Crypt, @Ref OUTPUT, @St OUTPUT, @Why OUTPUT;
SELECT 'Toll' AS Channel, @St AS Status, @Why AS Reason, @Ref AS TxnRef;

-- 4. Replay test: same toll request again with same nonce, new read id -> declined
EXEC pay.usp_Pay_Toll '34161FA820328E4000000001', 'TOLL001', 'L04', 'KA01AB1234', 'READ-900002',
     320.00, @Nonce, @Ts, @Crypt, @Ref OUTPUT, @St OUTPUT, @Why OUTPUT;
SELECT 'Toll replay' AS Channel, @St AS Status, @Why AS Reason;

-- One statement covering all three places
DECLARE @From DATETIME2 = DATEADD(DAY, -1, SYSUTCDATETIME()), @To DATETIME2 = DATEADD(DAY, 1, SYSUTCDATETIME());
EXEC pay.usp_Customer_UnifiedStatement @CustId, @From, @To;
GO
