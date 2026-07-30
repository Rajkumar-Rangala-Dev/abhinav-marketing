import { Body, Controller, Param, Post } from '@nestjs/common';
import { FulfillmentService } from './fulfillment.service';
import { PackDto } from './dto/pack.dto';

/** Picker app endpoints (dark-store operations). */
@Controller('fulfillment/orders/:orderId')
export class FulfillmentController {
  constructor(private readonly fulfillment: FulfillmentService) {}

  @Post('start-picking')
  startPicking(@Param('orderId') orderId: string) {
    return this.fulfillment.startPicking(orderId);
  }

  @Post('pack')
  pack(@Param('orderId') orderId: string, @Body() dto: PackDto) {
    return this.fulfillment.pack(orderId, dto.lines);
  }
}
