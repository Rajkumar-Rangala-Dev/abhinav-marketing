import { Body, Controller, Param, Post } from '@nestjs/common';
import { DeliveryService } from './delivery.service';
import { DeliverDto } from './dto/deliver.dto';

/** Rider/dispatch endpoints. */
@Controller('delivery/orders/:orderId')
export class DeliveryController {
  constructor(private readonly delivery: DeliveryService) {}

  @Post('assign')
  assign(@Param('orderId') orderId: string) {
    return this.delivery.assignNearestRider(orderId);
  }

  @Post('dispatch')
  dispatch(@Param('orderId') orderId: string) {
    return this.delivery.dispatch(orderId);
  }

  @Post('deliver')
  deliver(@Param('orderId') orderId: string, @Body() dto: DeliverDto) {
    return this.delivery.markDelivered(orderId, dto.otp);
  }
}
