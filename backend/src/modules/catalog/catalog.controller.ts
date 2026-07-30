import { Controller, Get, Param } from '@nestjs/common';
import { CatalogService } from './catalog.service';

@Controller('zones/:zoneId/storefront')
export class CatalogController {
  constructor(private readonly catalog: CatalogService) {}

  @Get()
  getStorefront(@Param('zoneId') zoneId: string) {
    return this.catalog.getStorefront(zoneId);
  }
}
