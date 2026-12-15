import 'server-only';
import type z from 'zod';
import { QueryParamsSchema } from '@/lib/validations';

export interface PaginationParams {
  page?: number;
  pageSize?: number;
}

export interface PaginationResult {
  offset: number;
  limit: number;
}

type RawSearchParams = Record<string, string | string[] | undefined>;
export type ParsedQueryParams = z.output<typeof QueryParamsSchema>;

function firstParam(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

export function parseSearchQueryParams(
  params: RawSearchParams,
  defaultPageSize = 10
): ParsedQueryParams {
  const pageResult = QueryParamsSchema.shape.page.safeParse(
    firstParam(params.page) || 1
  );
  const pageSizeResult = QueryParamsSchema.shape.pageSize.safeParse(
    firstParam(params.pageSize) || defaultPageSize
  );

  return {
    page: pageResult.success ? pageResult.data : 1,
    pageSize: pageSizeResult.success ? pageSizeResult.data : defaultPageSize,
    query: firstParam(params.query),
    filter: firstParam(params.filter),
    sort: firstParam(params.sort),
  };
}

export function getPagination(
  params: PaginationParams,
  defaults: { page: number; pageSize: number } = { page: 1, pageSize: 10 }
): PaginationResult {
  const page = params.page ?? defaults.page;
  const pageSize = params.pageSize ?? defaults.pageSize;

  return {
    offset: (page - 1) * pageSize,
    limit: pageSize,
  };
}

export async function resolveTotalCount(
  pageLength: number,
  { offset, limit }: PaginationResult,
  count: () => Promise<number>
): Promise<number> {
  if (offset >= 0 && pageLength < limit && (offset === 0 || pageLength > 0)) {
    return offset + pageLength;
  }

  return count();
}
