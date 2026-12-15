import { orpc } from '@/lib/orpc';
import { getQueryClient, HydrateClient } from '@/lib/query/hydration';
import { WorkspaceEditor } from '@/modules/home/workspace/components/workspace-editor';

export default async function WorkspaceEditorPage({ params }: RouteParams) {
  const { id } = await params;
  const queryClient = getQueryClient();

  await queryClient.prefetchQuery(
    orpc.workspace.get.queryOptions({ input: { id } })
  );

  return (
    <HydrateClient client={queryClient}>
      <WorkspaceEditor id={id} />
    </HydrateClient>
  );
}
