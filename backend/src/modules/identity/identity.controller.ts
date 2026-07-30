import { Controller, Get } from '@nestjs/common';
import { CurrentUserId } from '../../common/http/current-user.decorator';
import { IdentityService } from './identity.service';

@Controller()
export class IdentityController {
  constructor(private readonly identity: IdentityService) {}

  @Get('me')
  me(@CurrentUserId() userId: string) {
    return this.identity.me(userId);
  }
}
