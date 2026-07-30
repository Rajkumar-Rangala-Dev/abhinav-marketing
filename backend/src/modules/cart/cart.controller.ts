import { Body, Controller, Delete, Get, Param, Post } from '@nestjs/common';
import { CurrentUserId } from '../../common/http/current-user.decorator';
import { CartService } from './cart.service';
import { AddItemDto } from './dto/add-item.dto';

@Controller('cart')
export class CartController {
  constructor(private readonly cart: CartService) {}

  @Post('items')
  addItem(@CurrentUserId() userId: string, @Body() dto: AddItemDto) {
    return this.cart.addItem(userId, dto.zoneId, dto.productId, dto.requestedQty);
  }

  @Get(':cartId')
  getCart(@Param('cartId') cartId: string) {
    return this.cart.getCart(cartId);
  }

  @Delete(':cartId/items/:productId')
  removeItem(
    @Param('cartId') cartId: string,
    @Param('productId') productId: string,
  ) {
    return this.cart.removeItem(cartId, productId);
  }
}
