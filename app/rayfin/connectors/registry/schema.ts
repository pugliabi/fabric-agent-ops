import type { GraphQLBackedConnector } from '@microsoft/rayfin-connector-fabric-graphql';
import type { ConnectorConfig } from '@microsoft/rayfin-connectors';

import { AliasOverride } from './AliasOverride.js';
import { PrincipalRegistry } from './PrincipalRegistry.js';

export { AliasOverride } from './AliasOverride.js';
export { PrincipalRegistry } from './PrincipalRegistry.js';

export const connectorConfig = {
  connector: 'fabric-sqldatabase',
  operations: ['read', 'create', 'update', 'delete'],
  entities: { AliasOverride, PrincipalRegistry },
} as const satisfies ConnectorConfig;

export type RegistrySchema = GraphQLBackedConnector<
  { AliasOverride: typeof AliasOverride; PrincipalRegistry: typeof PrincipalRegistry },
  typeof connectorConfig
>;
