import { Injectable, Logger, NotFoundException } from '@nestjs/common';
import { PrismaService } from '../../common/prisma/prisma.service';
import { PaymentMethod, PaymentStatus } from '../../common/enums';
import { paiseToRupees } from '../../common/money/money.util';

/**
 * Mock payment gateway modelling the pre-auth -> capture lifecycle used for
 * variable-weight orders (as with Razorpay). In production this class becomes a
 * thin adapter over the real gateway SDK; the method surface stays the same.
 */
@Injectable()
export class PaymentsService {
  private readonly logger = new Logger(PaymentsService.name);

  constructor(private readonly prisma: PrismaService) {}

  /** Authorize (hold) the estimate + buffer. COD is recorded but not held. */
  async preauthorize(orderId: string, method: string, amount: number) {
    const payment = await this.prisma.payment.create({
      data: {
        orderId,
        method,
        preauthAmount: amount,
        status:
          method === PaymentMethod.COD
            ? PaymentStatus.PREAUTHORIZED // COD: nothing to hold, tracked for collection
            : PaymentStatus.PREAUTHORIZED,
      },
    });
    this.logger.log(
      `preauthorized ${paiseToRupees(amount)} for order ${orderId} (${method})`,
    );
    return payment;
  }

  /**
   * Capture the final amount after weight reconciliation. Capture never exceeds
   * the authorized amount; if the actual bill somehow exceeds the pre-auth we
   * capture the ceiling and flag it (the buffer is sized to avoid this).
   */
  async capture(orderId: string, finalAmount: number) {
    const payment = await this.prisma.payment.findUnique({ where: { orderId } });
    if (!payment) throw new NotFoundException(`No payment for order ${orderId}`);

    const captured = Math.min(finalAmount, payment.preauthAmount);
    if (finalAmount > payment.preauthAmount) {
      this.logger.warn(
        `order ${orderId}: final ${paiseToRupees(finalAmount)} exceeds pre-auth ${paiseToRupees(
          payment.preauthAmount,
        )}; capturing ceiling`,
      );
    }
    const updated = await this.prisma.payment.update({
      where: { orderId },
      data: { capturedAmount: captured, status: PaymentStatus.CAPTURED },
    });
    this.logger.log(`captured ${paiseToRupees(captured)} for order ${orderId}`);
    return updated;
  }

  /** Refund (e.g. when the packed weight is lighter than the pre-auth hold). */
  async refund(orderId: string, amount: number, reason: string) {
    if (amount <= 0) return null;
    const payment = await this.prisma.payment.findUnique({ where: { orderId } });
    if (!payment) throw new NotFoundException(`No payment for order ${orderId}`);
    const refund = await this.prisma.refund.create({
      data: { paymentId: payment.id, amount, reason },
    });
    this.logger.log(
      `refunded ${paiseToRupees(amount)} for order ${orderId} (${reason})`,
    );
    return refund;
  }

  /** Void the authorization when an order is cancelled before capture. */
  async voidAuth(orderId: string) {
    const payment = await this.prisma.payment.findUnique({ where: { orderId } });
    if (!payment) return null;
    return this.prisma.payment.update({
      where: { orderId },
      data: { status: PaymentStatus.VOIDED },
    });
  }
}
