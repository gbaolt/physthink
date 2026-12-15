import 'server-only';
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

function firstParam(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

export function parseSearchQueryParams(
  params: RawSearchParams,
  defaultPageSize = 10
): QueryParams {
  const parsed = QueryParamsSchema.safeParse({
    page: firstParam(params.page) || 1,
    pageSize: firstParam(params.pageSize) || defaultPageSize,
    query: firstParam(params.query),
    filter: firstParam(params.filter),
    sort: firstParam(params.sort),
  });

  if (parsed.success) {
    return parsed.data;
  }

  return {
    page: 1,
    pageSize: defaultPageSize,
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
