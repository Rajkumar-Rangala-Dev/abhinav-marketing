import { Type } from 'class-transformer';
import {
  ArrayNotEmpty,
  IsArray,
  IsInt,
  IsString,
  Min,
  ValidateNested,
} from 'class-validator';

export class PackedLineDto {
  @IsString()
  productId!: string;

  /** Actual packed quantity in base units (grams for KG, count for PIECE). */
  @Type(() => Number)
  @IsInt()
  @Min(0)
  packedQty!: number;
}

export class PackDto {
  @IsArray()
  @ArrayNotEmpty()
  @ValidateNested({ each: true })
  @Type(() => PackedLineDto)
  lines!: PackedLineDto[];
}
