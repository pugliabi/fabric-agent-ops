import { entity, text, role } from '@microsoft/rayfin-core';
import { Source } from '@microsoft/rayfin-connectors';

@role('authenticated', ['read', 'create', 'update', 'delete'])
@entity()
export class AliasOverride extends Source({
  schema: 'dbo', table: 'alias_override', primaryKey: ['aliasKey'],
}) {
  @text({ column: 'alias_key', max: 300 }) aliasKey!: string;
  @text({ column: 'principal_key', max: 300 }) principalKey!: string;
  @text({ max: 10 }) action!: string;
}
