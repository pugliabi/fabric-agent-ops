import { browserSession } from '@microsoft/rayfin-auth';
import { ensureSignedInWithFabric, initEmbeddedAuth, type FabricAuthOptions } from '@microsoft/rayfin-auth-provider-fabric';
import { RayfinClient, resolveRayfinConfig } from '@microsoft/rayfin-client';
import { fabricSemanticModel } from '@microsoft/rayfin-connector-fabric-semanticmodel';
import { connectorsService } from '@microsoft/rayfin-connectors';
import { functionsService } from '@microsoft/rayfin-functions';

import { connectorConfig as modelConfig, type ModelSchema } from '../rayfin/connectors/model/schema';
import { connectorConfig as registryConfig, type RegistrySchema } from '../rayfin/connectors/registry/schema';
import type { AppFunctionsSchema } from '../rayfin/functions/src/types';
import { toRows, type Row } from './logic';

type Connectors = { model: ModelSchema; registry: RegistrySchema };

const env = import.meta.env;
const resolved = await resolveRayfinConfig({
  apiUrl: env.VITE_RAYFIN_API_URL,
  publishableKey: env.VITE_RAYFIN_PUBLISHABLE_KEY,
  workspaceId: env.VITE_FABRIC_WORKSPACE_ID,
  itemId: env.VITE_FABRIC_ITEM_ID,
  portalUrl: env.VITE_FABRIC_PORTAL_URL,
});

export const client = RayfinClient.create({
  baseUrl: resolved.baseUrl!,
  publishableKey: resolved.publishableKey!,
  runtimeConfig: resolved.runtimeConfig,
  auth: browserSession({ storage: true }),
  services: {
    functions: functionsService<AppFunctionsSchema>(),
    connectors: connectorsService<Connectors>({
      configs: { model: modelConfig, registry: registryConfig },
      runtime: { model: fabricSemanticModel() },
    }),
  },
});

const fabric: FabricAuthOptions = {
  workspaceId: resolved.runtimeConfig?.workspaceId ?? env.VITE_FABRIC_WORKSPACE_ID,
  projectId: resolved.runtimeConfig?.itemId ?? env.VITE_FABRIC_ITEM_ID,
  fabricPortalUrl: resolved.runtimeConfig?.portalUrl ?? env.VITE_FABRIC_PORTAL_URL,
  tenantId: resolved.runtimeConfig?.tenantId,
  returnOrigin: window.location.origin,
};

/** Signs in silently inside Fabric. Returns null when opened on its own, where a click is needed. */
export const signInSilently = () => initEmbeddedAuth(client.auth, fabric);
export const signIn = () => ensureSignedInWithFabric(client.auth, fabric);

/** Runs DAX against AgentOps_SM. Every number in the app comes through here. */
export async function dax(query: string): Promise<Row[]> {
  const result = await client.connectors.model.executeQuery({ query });
  if (result.status !== 'success') throw new Error(result.error.message);
  return toRows(result.table.columns.map((c) => c.name), result.table.rows);
}
