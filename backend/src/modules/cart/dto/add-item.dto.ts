import { Type } from 'class-transformer';
import { IsInt, IsString, Min } from 'class-validator';

export class AddItemDto {
  @IsString()
  zoneId!: string;

  @IsString()
  productId!: string;

  /** Base units: grams for KG products, count for PIECE products. */
  @Type(() => Number)
  @IsInt()
  @Min(1)
  requestedQty!: number;
}
