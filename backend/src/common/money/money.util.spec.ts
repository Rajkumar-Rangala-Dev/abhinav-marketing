import { UnitType } from '../enums';
import {
  computeLineTotal,
  computePreauthAmount,
  paiseToRupees,
} from './money.util';

describe('money.util', () => {
  describe('computeLineTotal', () => {
    it('prices KG products per kg from a gram quantity', () => {
      // ₹40/kg, 1000 g -> ₹40.00
      expect(computeLineTotal(UnitType.KG, 4000, 1000)).toBe(4000);
      // ₹40/kg, 250 g -> ₹10.00
      expect(computeLineTotal(UnitType.KG, 4000, 250)).toBe(1000);
      // ₹60/kg, 100 g -> ₹6.00
      expect(computeLineTotal(UnitType.KG, 6000, 100)).toBe(600);
    });

    it('rounds fractional paise to the nearest paise', () => {
      // ₹40/kg, 970 g -> 3880 paise exactly
      expect(computeLineTotal(UnitType.KG, 4000, 970)).toBe(3880);
      // ₹33/kg, 333 g -> 3300*333/1000 = 1098.9 -> 1099
      expect(computeLineTotal(UnitType.KG, 3300, 333)).toBe(1099);
    });

    it('prices PIECE products per unit', () => {
      expect(computeLineTotal(UnitType.PIECE, 3500, 2)).toBe(7000);
      expect(computeLineTotal(UnitType.PIECE, 500, 6)).toBe(3000);
    });

    it('rejects invalid inputs', () => {
      expect(() => computeLineTotal(UnitType.KG, -1, 100)).toThrow();
      expect(() => computeLineTotal(UnitType.KG, 4000, -5)).toThrow();
      expect(() => computeLineTotal(UnitType.KG, 4000, 10.5)).toThrow();
    });
  });

  describe('computePreauthAmount', () => {
    it('adds the buffer and rounds up', () => {
      // ₹100 estimate + 15% -> ₹115.00
      expect(computePreauthAmount(10000, 0.15)).toBe(11500);
      // rounds up so we never under-authorize
      expect(computePreauthAmount(10001, 0.15)).toBe(11502);
    });

    it('supports a zero buffer', () => {
      expect(computePreauthAmount(12345, 0)).toBe(12345);
    });
  });

  describe('paiseToRupees', () => {
    it('formats paise as rupees', () => {
      expect(paiseToRupees(4000)).toBe('₹40.00');
      expect(paiseToRupees(-1550)).toBe('-₹15.50');
    });
  });
});
