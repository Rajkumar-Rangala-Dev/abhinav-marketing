import { Controller, Get, Query } from '@nestjs/common';
import { CheckServiceabilityDto } from './dto/check-serviceability.dto';
import { ServiceabilityService } from './serviceability.service';

@Controller()
export class ServiceabilityController {
  constructor(private readonly serviceability: ServiceabilityService) {}

  /** GET /zones — active zones + their dark stores. */
  @Get('zones')
  listZones() {
    return this.serviceability.listZones();
  }

  /** GET /serviceability/check?lat=..&lng=.. — the geo gate on address entry. */
  @Get('serviceability/check')
  check(@Query() query: CheckServiceabilityDto) {
    return this.serviceability.check({ lat: query.lat, lng: query.lng });
  }
}
