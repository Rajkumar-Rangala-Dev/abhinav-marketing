import { IsString } from 'class-validator';

export class DeliverDto {
  @IsString()
  otp!: string;
}
