import { Body, Controller, Get, Param, Post } from '@nestjs/common';
import { CurrentUserId } from '../../common/http/current-user.decorator';
import { OrdersService } from './orders.service';
import { CheckoutDto } from './dto/checkout.dto';
import { CancelDto } from './dto/cancel.dto';

@Controller('orders')
export class OrdersController {
  constructor(private readonly orders: OrdersService) {}

  @Post('checkout')
  checkout(@CurrentUserId() userId: string, @Body() dto: CheckoutDto) {
    return this.orders.checkout({
      userId,
      cartId: dto.cartId,
      addressId: dto.addressId,
      paymentMethod: dto.paymentMethod,
      darkStoreId: dto.darkStoreId,
    });
  }

  @Get(':orderId')
  getOrder(@Param('orderId') orderId: string) {
    return this.orders.getOrder(orderId);
  }

  @Post(':orderId/cancel')
  cancel(@Param('orderId') orderId: string, @Body() dto: CancelDto) {
    return this.orders.cancel(orderId, dto.reason ?? 'customer_cancelled');
  }
}
