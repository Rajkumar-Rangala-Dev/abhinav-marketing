/* eslint-disable no-console */
import { PrismaClient } from '@prisma/client';

const prisma = new PrismaClient();

// Rupees -> paise helper for readable seed data.
const rs = (rupees: number) => Math.round(rupees * 100);

// Days-from-now -> Date helper for batch expiries.
const daysFromNow = (d: number) =>
  new Date(Date.now() + d * 24 * 60 * 60 * 1000);

/**
 * Visakhapatnam serviceable zone — a polygon (~20 km footprint) around the city
 * centre (17.6868, 83.2185). Stored as GeoJSON-style [lng, lat] pairs.
 */
const VIZAG_POLYGON: [number, number][] = [
  [83.03, 17.86],
  [83.41, 17.86],
  [83.45, 17.68],
  [83.41, 17.51],
  [83.03, 17.51],
  [82.99, 17.68],
  [83.03, 17.86],
];

async function reset() {
  // Delete in FK-safe order.
  await prisma.orderEvent.deleteMany();
  await prisma.refund.deleteMany();
  await prisma.payment.deleteMany();
  await prisma.delivery.deleteMany();
  await prisma.pickTask.deleteMany();
  await prisma.orderItem.deleteMany();
  await prisma.order.deleteMany();
  await prisma.cartItem.deleteMany();
  await prisma.cart.deleteMany();
  await prisma.stockReservation.deleteMany();
  await prisma.stockBatch.deleteMany();
  await prisma.priceRule.deleteMany();
  await prisma.zoneProduct.deleteMany();
  await prisma.product.deleteMany();
  await prisma.category.deleteMany();
  await prisma.deliverySlot.deleteMany();
  await prisma.rider.deleteMany();
  await prisma.darkStore.deleteMany();
  await prisma.zone.deleteMany();
  await prisma.address.deleteMany();
  await prisma.user.deleteMany();
}

async function main() {
  await reset();

  // ── Zone + dark stores ─────────────────────────────────────────────
  const zone = await prisma.zone.create({
    data: {
      name: 'Visakhapatnam City',
      city: 'Visakhapatnam',
      status: 'active',
      polygon: JSON.stringify(VIZAG_POLYGON),
    },
  });

  const dsCentral = await prisma.darkStore.create({
    data: {
      name: 'Vizag Central DS (Siripuram)',
      zoneId: zone.id,
      lat: 17.71,
      lng: 83.305,
      serviceRadiusKm: 6,
    },
  });
  const dsGajuwaka = await prisma.darkStore.create({
    data: {
      name: 'Gajuwaka DS',
      zoneId: zone.id,
      lat: 17.68,
      lng: 83.2,
      serviceRadiusKm: 6,
    },
  });

  // ── Categories ─────────────────────────────────────────────────────
  const leafy = await prisma.category.create({
    data: { name: 'Leafy Greens', sortOrder: 1 },
  });
  const roots = await prisma.category.create({
    data: { name: 'Root Vegetables', sortOrder: 2 },
  });
  const everyday = await prisma.category.create({
    data: { name: 'Everyday Vegetables', sortOrder: 3 },
  });

  // ── Products (KG variable-weight + a couple of PIECE items) ─────────
  type Seed = {
    name: string;
    categoryId: string;
    unitType: 'KG' | 'PIECE';
    stepQty: number;
    pricePerUnit: number; // paise per kg or per piece
    mrp: number;
    shelfLifeDays: number;
  };

  const seeds: Seed[] = [
    { name: 'Tomato', categoryId: everyday.id, unitType: 'KG', stepQty: 250, pricePerUnit: rs(40), mrp: rs(48), shelfLifeDays: 5 },
    { name: 'Onion', categoryId: everyday.id, unitType: 'KG', stepQty: 250, pricePerUnit: rs(35), mrp: rs(42), shelfLifeDays: 20 },
    { name: 'Potato', categoryId: roots.id, unitType: 'KG', stepQty: 250, pricePerUnit: rs(30), mrp: rs(36), shelfLifeDays: 25 },
    { name: 'Carrot', categoryId: roots.id, unitType: 'KG', stepQty: 250, pricePerUnit: rs(50), mrp: rs(60), shelfLifeDays: 10 },
    { name: 'Palak (Spinach)', categoryId: leafy.id, unitType: 'KG', stepQty: 250, pricePerUnit: rs(25), mrp: rs(30), shelfLifeDays: 3 },
    { name: 'Green Chilli', categoryId: everyday.id, unitType: 'KG', stepQty: 100, pricePerUnit: rs(60), mrp: rs(72), shelfLifeDays: 7 },
    { name: 'Coconut', categoryId: everyday.id, unitType: 'PIECE', stepQty: 1, pricePerUnit: rs(35), mrp: rs(40), shelfLifeDays: 15 },
    { name: 'Lemon', categoryId: everyday.id, unitType: 'PIECE', stepQty: 1, pricePerUnit: rs(5), mrp: rs(6), shelfLifeDays: 12 },
  ];

  const products: { id: string; name: string; unitType: string; stepQty: number }[] = [];
  for (const s of seeds) {
    const p = await prisma.product.create({
      data: {
        name: s.name,
        categoryId: s.categoryId,
        unitType: s.unitType,
        isVariableWeight: s.unitType === 'KG',
        stepQty: s.stepQty,
        grade: 'A',
        shelfLifeDays: s.shelfLifeDays,
        description: `Farm-fresh ${s.name.toLowerCase()} sourced daily.`,
      },
    });
    products.push({ id: p.id, name: p.name, unitType: p.unitType, stepQty: p.stepQty });

    // List + price in the zone.
    await prisma.zoneProduct.create({
      data: { productId: p.id, zoneId: zone.id, isListed: true },
    });
    await prisma.priceRule.create({
      data: {
        productId: p.id,
        zoneId: zone.id,
        pricePerUnit: s.pricePerUnit,
        mrp: s.mrp,
      },
    });

    // Stock at BOTH dark stores. Two batches each with different expiry so
    // FEFO has something to order. KG qty in grams, PIECE qty in count.
    const baseQty = s.unitType === 'KG' ? 40000 : 60; // 40 kg or 60 pieces
    for (const ds of [dsCentral, dsGajuwaka]) {
      await prisma.stockBatch.create({
        data: {
          productId: p.id,
          darkStoreId: ds.id,
          harvestDate: daysFromNow(-1),
          expiryDate: daysFromNow(Math.max(1, s.shelfLifeDays - 2)),
          grade: 'A',
          qtyReceived: baseQty,
          qtyAvailable: baseQty,
          unitCost: Math.round(s.pricePerUnit * 0.7),
        },
      });
      await prisma.stockBatch.create({
        data: {
          productId: p.id,
          darkStoreId: ds.id,
          harvestDate: daysFromNow(0),
          expiryDate: daysFromNow(s.shelfLifeDays),
          grade: 'A',
          qtyReceived: baseQty,
          qtyAvailable: baseQty,
          unitCost: Math.round(s.pricePerUnit * 0.7),
        },
      });
    }
  }

  // ── Riders ──────────────────────────────────────────────────────────
  await prisma.rider.create({
    data: { name: 'Ravi', vehicleType: 'bike', lat: 17.712, lng: 83.306, status: 'available' },
  });
  await prisma.rider.create({
    data: { name: 'Suresh', vehicleType: 'bike', lat: 17.681, lng: 83.201, status: 'available' },
  });

  // ── Demo customer + address (inside the zone, near MVP Colony) ───────
  const customer = await prisma.user.create({
    data: { phone: '+919000000001', name: 'Demo Customer', role: 'customer' },
  });
  const address = await prisma.address.create({
    data: {
      userId: customer.id,
      label: 'Home',
      lat: 17.74,
      lng: 83.335,
      line1: 'Flat 3B, Sea View Apartments',
      area: 'MVP Colony',
      pincode: '530017',
      isDefault: true,
    },
  });

  const ids = {
    userId: customer.id,
    addressId: address.id,
    zoneId: zone.id,
    darkStores: { central: dsCentral.id, gajuwaka: dsGajuwaka.id },
    products: Object.fromEntries(products.map((p) => [p.name, p.id])),
  };
  // Write machine-readable IDs for scripts/demo.sh (gitignored).
  // eslint-disable-next-line @typescript-eslint/no-var-requires
  const fs = require('fs');
  // eslint-disable-next-line @typescript-eslint/no-var-requires
  const path = require('path');
  fs.writeFileSync(
    path.join(__dirname, '.seed-ids.json'),
    JSON.stringify(ids, null, 2),
  );

  console.log('\n✅ Seed complete. Use these IDs for the demo flow:\n');
  console.log(JSON.stringify(ids, null, 2));
  console.log('\nAddress is inside the zone: lat 17.74, lng 83.335');
  console.log('Try an OUT-of-zone point for /serviceability/check: lat 16.5, lng 80.6 (Vijayawada)\n');
}

main()
  .then(() => prisma.$disconnect())
  .catch(async (e) => {
    console.error(e);
    await prisma.$disconnect();
    process.exit(1);
  });
