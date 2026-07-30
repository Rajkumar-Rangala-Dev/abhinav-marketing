import { Injectable, NotFoundException } from '@nestjs/common';
import { PrismaService } from '../../common/prisma/prisma.service';

/**
 * Minimal identity read model for the MVP. Real OTP login + JWT issuance is the
 * production Identity service; here users/addresses are seeded and the caller is
 * identified via the x-user-id header (see CurrentUserId decorator).
 */
@Injectable()
export class IdentityService {
  constructor(private readonly prisma: PrismaService) {}

  async me(userId: string) {
    const user = await this.prisma.user.findUnique({
      where: { id: userId },
      include: { addresses: true },
    });
    if (!user) throw new NotFoundException('User not found');
    return user;
  }
}
