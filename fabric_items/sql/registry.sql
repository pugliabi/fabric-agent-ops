-- The only tables people write to. Safe to run more than once.
IF OBJECT_ID('dbo.principal_registry') IS NULL
CREATE TABLE dbo.principal_registry (
    principal_key    nvarchar(300)  NOT NULL PRIMARY KEY,
    label            nvarchar(20)   NULL CHECK (label IN ('Agent', 'Automation', 'Human', 'Ignore')),
    agent_name       nvarchar(200)  NULL,
    owner_upn        nvarchar(320)  NULL,
    tool             nvarchar(200)  NULL,
    mixed            bit            NOT NULL DEFAULT 0,
    suggested_label  nvarchar(20)   NULL,
    suggested_reason nvarchar(500)  NULL,
    evidence         nvarchar(max)  NULL,
    verified_by      nvarchar(320)  NULL,
    verified_at      datetime2(0)   NULL
);
GO
IF OBJECT_ID('dbo.alias_override') IS NULL
CREATE TABLE dbo.alias_override (
    alias_key     nvarchar(300) NOT NULL PRIMARY KEY,
    principal_key nvarchar(300) NOT NULL,
    action        nvarchar(10)  NOT NULL CHECK (action IN ('merge', 'split'))
);
GO
IF OBJECT_ID('dbo.app_settings') IS NULL
CREATE TABLE dbo.app_settings (
    [key] nvarchar(100) NOT NULL PRIMARY KEY,
    value nvarchar(max) NULL
);
GO
