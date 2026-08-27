import {Platform} from 'react-native';
import {useAppStore} from '../store';

class NotificationService {
  private notifeeModule: any = null;

  constructor() {
    try {
      this.notifeeModule = require('@notifee/react-native').default;
    } catch {
      this.notifeeModule = null;
    }
  }

  async sendLocalAlert(title: string, body: string, channelId: string = 'figment_security') {
    const {notificationsEnabled} = useAppStore.getState();
    if (!notificationsEnabled) return;

    if (!this.notifeeModule) {
      // Fallback if native module not linked
      return;
    }

    try {
      if (Platform.OS === 'android') {
        await this.notifeeModule.createChannel({
          id: channelId,
          name: 'FIGMENT Security Alerts',
          importance: 4, // High importance
          sound: 'default',
          vibration: true,
        });
      }

      await this.notifeeModule.displayNotification({
        title,
        body,
        android: {
          channelId,
          smallIcon: 'ic_launcher',
          color: '#5B3DF5',
          pressAction: {
            id: 'default',
          },
        },
      });
    } catch {
      // Graceful ignore
    }
  }

  async sendBlockedPaymentAlert(amount: number, receiver: string) {
    await this.sendLocalAlert(
      '🛡️ High-Risk Payment Blocked',
      `FIGMENT Shield blocked a suspicious transfer of ₹${amount} to ${receiver}.`,
      'figment_fraud_alert',
    );
  }

  async sendWarningAlert(amount: number, receiver: string) {
    await this.sendLocalAlert(
      '⚠️ Suspicious Payment Review',
      `Safety review triggered for ₹${amount} to ${receiver}. Tap to check risk details.`,
      'figment_security',
    );
  }

  async sendProtectionSummary(count: number) {
    await this.sendLocalAlert(
      '🛡️ FIGMENT Weekly Protection',
      `You are fully protected! ${count} transactions analyzed with 0 security compromises.`,
      'figment_summary',
    );
  }
}

export const notificationService = new NotificationService();
