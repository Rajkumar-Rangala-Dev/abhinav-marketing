import { IsIn, IsOptional, IsString } from 'class-validator';
import { PaymentMethod } from '../../../common/enums';

export class CheckoutDto {
  @IsString()
  cartId!: string;

  @IsString()
  addressId!: string;

  @IsIn(Object.values(PaymentMethod))
  paymentMethod!: string;

  @IsOptional()
  @IsString()
  darkStoreId?: string;
}
