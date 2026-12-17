import { UserDataFunctions, AudienceType, type RayfinContext } from '@microsoft/fabric-user-data-functions';

const udf = new UserDataFunctions();

// Filled in by agent-ops at install time. Fixed here so a caller can only ever touch this one pipeline.
const JOBS = 'https://api.fabric.microsoft.com/v1/workspaces/{{WORKSPACE_ID}}/items/{{PIPELINE_ID}}/jobs/instances';

type NoData = Record<string, never>;

async function latestStatus(token: string): Promise<string> {
  const res = await fetch(JOBS, { headers: { Authorization: `Bearer ${token}` } });
  if (!res.ok) throw new Error(`Fabric returned ${res.status} when reading the pipeline status`);
  const jobs = ((await res.json()) as { value: { status: string; startTimeUtc?: string }[] }).value;
  jobs.sort((a, b) => (b.startTimeUtc ?? '9999').localeCompare(a.startTimeUtc ?? '9999'));
  return jobs[0]?.status ?? 'None';
}

/** Runs as the app owner, so people who can label identities do not need rights on the pipeline. */
udf.func('startRefresh', async (ctx: RayfinContext<NoData, AudienceType.Fabric>): Promise<string> => {
  const token = ctx.Tokens.Fabric;
  const status = await latestStatus(token);
  if (status === 'InProgress' || status === 'NotStarted') return status;
  const res = await fetch(`${JOBS}?jobType=Pipeline`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ executionData: { parameters: { days: 0 } } }),
  });
  if (!res.ok) throw new Error(`Fabric returned ${res.status} when starting the pipeline`);
  return 'NotStarted';
}, []);

udf.func('refreshStatus', async (ctx: RayfinContext<NoData, AudienceType.Fabric>): Promise<string> => {
  return await latestStatus(ctx.Tokens.Fabric);
}, []);
