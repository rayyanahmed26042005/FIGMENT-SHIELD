import type {BehaviourTelemetry, InteractionInfo} from '../types';

export class TelemetryEngine {
  private screenOpenTime: number = 0;
  private confirmationStartTime: number = 0;
  private keystrokes: {key: string; timestamp: number}[] = [];
  private amountEditCount = 0;
  private receiverEditCount = 0;
  private noteEditCount = 0;
  private backspaceCount = 0;
  private pasteCount = 0;
  private focusChangeCount = 0;
  private lastKeystrokeTime = 0;
  private idlePauses: number[] = [];
  private screenRevisitCount = 0;
  private totalTypingDurationMs = 0;
  private amountEntryStart = 0;
  private largestPauseDuringAmount = 0;
  private _warningDismissed = false;
  private _copyPasteDetected = false;

  reset() {
    this.screenOpenTime = Date.now();
    this.confirmationStartTime = 0;
    this.keystrokes = [];
    this.amountEditCount = 0;
    this.receiverEditCount = 0;
    this.noteEditCount = 0;
    this.backspaceCount = 0;
    this.pasteCount = 0;
    this.focusChangeCount = 0;
    this.lastKeystrokeTime = 0;
    this.idlePauses = [];
    this.totalTypingDurationMs = 0;
    this.amountEntryStart = 0;
    this.largestPauseDuringAmount = 0;
    this._warningDismissed = false;
    this._copyPasteDetected = false;
  }

  onScreenOpen() {
    this.screenOpenTime = Date.now();
  }

  /** Start the only timing window used for payment-risk telemetry.
   *
   * Details such as selecting a contact, typing a VPA, or adding an optional
   * note are not hesitation over the payment amount.  Starting this timer when
   * the amount keypad opens makes the reported duration match what the user
   * actually did before confirming the payment.
   */
  startPaymentEntry() {
    const now = Date.now();
    this.confirmationStartTime = now;
    this.amountEntryStart = 0;
    this.lastKeystrokeTime = 0;
    this.totalTypingDurationMs = 0;
    this.largestPauseDuringAmount = 0;
    this.amountEditCount = 0;
  }

  onScreenRevisit() {
    this.screenRevisitCount++;
  }

  onKeystroke(key: string = 'key') {
    const now = Date.now();
    this.keystrokes.push({key, timestamp: now});

    if (this.lastKeystrokeTime > 0) {
      const gap = now - this.lastKeystrokeTime;
      if (gap > 500) {
        this.idlePauses.push(gap);
      }
      if (this.amountEntryStart > 0 && gap > this.largestPauseDuringAmount) {
        this.largestPauseDuringAmount = gap;
      }
    }

    if (this.amountEntryStart === 0) {
      this.amountEntryStart = now;
    }
    this.totalTypingDurationMs = now - this.amountEntryStart;
    this.lastKeystrokeTime = now;
  }

  onBackspace() {
    this.backspaceCount++;
    this.onKeystroke('BACKSPACE');
  }

  onPaste() {
    this.pasteCount++;
    this._copyPasteDetected = true;
    this.onKeystroke('PASTE');
  }

  onFocusChange() {
    this.focusChangeCount++;
  }

  onAmountEditStart() {
    if (this.amountEntryStart === 0) {
      this.amountEntryStart = Date.now();
    }
  }

  onReceiverEdit() {
    // Keystrokes while entering an initially-empty receiver are not receiver
    // changes.  A genuine recipient change is recorded by the navigation
    // flow, not inferred from TextInput's onChangeText callback.
  }

  onNoteEdit() {
    this.noteEditCount++;
  }

  onWarningDismissed() {
    this._warningDismissed = true;
  }

  getConfirmationDwellMs(): number {
    const start = this.confirmationStartTime || this.screenOpenTime;
    return start > 0 ? Math.max(100, Date.now() - start) : 1200;
  }

  getAverageTypingSpeedMs(): number {
    if (this.keystrokes.length < 2) return 180.0;
    const first = this.keystrokes[0];
    const last = this.keystrokes[this.keystrokes.length - 1];
    if (!first || !last) return 180.0;
    const total = last.timestamp - first.timestamp;
    return Math.max(50, Math.round(total / (this.keystrokes.length - 1)));
  }

  isCopyPasteDetected(): boolean {
    return this._copyPasteDetected || this.pasteCount > 0;
  }

  getInteractionInfo(): InteractionInfo {
    const dwell = this.getConfirmationDwellMs();
    return {
      confirmation_dwell_time_ms: dwell,
      amount_entry_duration_ms: Math.max(200, this.totalTypingDurationMs),
      largest_pause_during_amount_entry_ms: Math.max(100, this.largestPauseDuringAmount),
      // Only deleting a digit is an edit. Entering 10000 is five key presses,
      // not five edits.
      amount_edit_count: this.backspaceCount,
      recipient_change_count: this.receiverEditCount,
      back_navigation_count: 0,
      retry_attempt_count: 0,
      warning_dismissed: this._warningDismissed,
      recipient_verified_before_payment: false,
    };
  }

  getBehaviourTelemetry(): BehaviourTelemetry {
    return {
      totalTypingDurationMs: this.totalTypingDurationMs,
      backspaceCount: this.backspaceCount,
      correctionCount: this.backspaceCount,
      focusChangeCount: this.focusChangeCount,
      reviewDurationMs: this.getConfirmationDwellMs(),
      idlePausesMs: this.idlePauses,
      receiverEditCount: this.receiverEditCount,
      noteEditCount: this.noteEditCount,
      screenRevisitCount: this.screenRevisitCount,
      pasteCount: this.pasteCount,
      keystrokes: this.keystrokes,
    };
  }
}

export const telemetry = new TelemetryEngine();
