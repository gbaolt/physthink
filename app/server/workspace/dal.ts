import 'server-only';

import { cacheLife, cacheTag } from 'next/cache';
import { prisma } from '@/lib/prisma';
import { getPagination, resolveTotalCount } from '../utils';
import type {
  CreateWorkspaceDTO,
  UpdateWorkspaceDTO,
  UpdateResponseFeedbackDTO,
  UpdateReasoningDurationsDTO,
} from './dto';
import { Prisma } from '@/generated/prisma/client';

type WorkspaceSort = 'newest' | 'oldest' | 'recent';

function getSortCriteria(
  sort?: WorkspaceSort
): Prisma.WorkspaceOrderByWithRelationInput {
  switch (sort) {
    case 'newest':
      return { createdAt: 'desc' };
    case 'oldest':
      return { createdAt: 'asc' };
    case 'recent':
      return { updatedAt: 'desc' };
    default:
      return { updatedAt: 'desc' };
  }
}

async function cachedFindMany(userId: string, params: QueryParams) {
  'use cache';
  cacheLife('minutes');
  cacheTag(`workspaces:${userId}`);

  const { page, pageSize, query, sort } = params;
  const { offset, limit } = getPagination({ page, pageSize });

  const where: Prisma.WorkspaceWhereInput = {
    userId,
    ...(query
      ? { title: { contains: query, mode: 'insensitive' as const } }
      : {}),
  };

  const workspaces = await prisma.workspace.findMany({
    where,
    select: {
      id: true,
      title: true,
      createdAt: true,
      updatedAt: true,
    },
    orderBy: getSortCriteria(sort as WorkspaceSort),
    skip: offset,
    take: limit,
  });
  const totalWorkspaces = await resolveTotalCount(
    workspaces.length,
    { offset, limit },
    () => prisma.workspace.count({ where })
  );

  return { workspaces, totalWorkspaces };
}

export class WorkspaceDAL {

  static async create(data: CreateWorkspaceDTO, userId: string) {
    return prisma.workspace.create({
      data: {
        title: data.title ?? 'Untitled Workspace',
        userId,
      },
      select: {
        id: true,
        title: true,
        createdAt: true,
        updatedAt: true,
      },
    });
  }

  static async findMany(userId: string, params: QueryParams) {
    return cachedFindMany(userId, params);
  }

  static async findById(id: string, userId: string) {
    return prisma.workspace.findFirst({
      relationLoadStrategy: 'join',
      where: { id, userId },
      select: {
        id: true,
        title: true,
        sceneData: true,
        createdAt: true,
        updatedAt: true,
        messages: {
          select: {
            id: true,
            role: true,
            content: true,
            parts: true,
            reasoningDurations: true,
            codeBlock: true,
            feedback: true,
            feedbackAt: true,
            createdAt: true,
          },
          orderBy: { createdAt: 'asc' },
        },
      },
    });
  }

  static async update(id: string, userId: string, data: UpdateWorkspaceDTO) {
    return prisma.workspace.updateMany({
      where: { id, userId },
      data: {
        ...(data.title !== undefined ? { title: data.title } : {}),
        ...(data.sceneData !== undefined ? { sceneData: data.sceneData } : {}),
      },
    });
  }

  static async delete(id: string, userId: string) {
    return prisma.workspace.deleteMany({
      where: { id, userId },
    });
  }

  static async updateMessageFeedback(
    data: UpdateResponseFeedbackDTO,
    userId: string
  ) {
    return prisma.workspaceMessage.updateMany({
      where: {
        id: data.messageId,
        role: 'assistant',
        workspace: {
          userId,
        },
      },
      data: {
        feedback: data.feedback,
        feedbackAt: data.feedback ? new Date() : null,
      },
    });
  }

  static async updateReasoningDurations(
    data: UpdateReasoningDurationsDTO,
    userId: string
  ) {
    if (data.messageId) {
      const updated = await prisma.workspaceMessage.updateMany({
        where: {
          id: data.messageId,
          role: 'assistant',
          workspaceId: data.workspaceId,
          workspace: {
            userId,
          },
        },
        data: {
          reasoningDurations: data.reasoningDurations,
        },
      });

      if (updated.count > 0) {
        return updated;
      }
    }

    const latestAssistant = await prisma.workspaceMessage.findFirst({
      where: {
        role: 'assistant',
        workspaceId: data.workspaceId,
        workspace: {
          userId,
        },
      },
      orderBy: { createdAt: 'desc' },
      select: { id: true },
    });

    if (!latestAssistant) {
      return { count: 0 };
    }

    return prisma.workspaceMessage.updateMany({
      where: {
        id: latestAssistant.id,
      },
      data: {
        reasoningDurations: data.reasoningDurations,
      },
    });
  }
}
