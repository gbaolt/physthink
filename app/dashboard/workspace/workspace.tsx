import { WorkspaceDAL } from '@/app/server/workspace/dal';
import { parseSearchQueryParams } from '@/app/server/utils';
import { requireSession } from '@/lib/session';
import { DataRenderer } from '@/components/data-renderer';
import { queryFetch } from '@/lib/query/helper';
import { WorkspaceCard } from '@/modules/home/workspace/components/workspace-card';
import {
  EmptyWorkspace,
  ErrorWorkspace,
} from '@/modules/home/workspace/layout/state';
import { NextPagination } from '@/components/ui/next-pagination';

export async function WorkspaceList({
  searchParams,
}: Pick<RouteParams, 'searchParams'>) {
  const session = await requireSession();
  const input = parseSearchQueryParams(await searchParams, 12);

  const result = await queryFetch({
    promise: WorkspaceDAL.findMany(session.user.id, input),
    fallbackMessage: 'Failed to get workspaces',
  });

  const { workspaces, totalWorkspaces } = result.success
    ? result.data
    : { workspaces: [], totalWorkspaces: 0 };

  return (
    <>
      <DataRenderer
        data={workspaces}
        success={result.success}
        error={result.error}
        renderEmpty={() => <EmptyWorkspace />}
        renderError={(message) => <ErrorWorkspace message={message} />}
        render={(workspaces) => (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {workspaces.map((workspace) => (
              <WorkspaceCard key={workspace.id} workspace={workspace} />
            ))}
          </div>
        )}
      />
      <NextPagination
        page={input.page}
        pageSize={input.pageSize}
        totalCount={totalWorkspaces}
        className="py-10"
      />
    </>
  );
}
