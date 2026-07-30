import {
  createParamDecorator,
  ExecutionContext,
  UnauthorizedException,
} from '@nestjs/common';

/**
 * MVP auth stand-in: the customer id is taken from the `x-user-id` header.
 * In production this is replaced by JWT/OTP auth (Identity service) — the
 * decorator surface (@CurrentUserId) stays identical, so controllers don't change.
 */
export const CurrentUserId = createParamDecorator(
  (_data: unknown, ctx: ExecutionContext): string => {
    const req = ctx.switchToHttp().getRequest();
    const userId = req.headers['x-user-id'];
    if (!userId || typeof userId !== 'string') {
      throw new UnauthorizedException('Missing x-user-id header');
    }
    return userId;
  },
);
