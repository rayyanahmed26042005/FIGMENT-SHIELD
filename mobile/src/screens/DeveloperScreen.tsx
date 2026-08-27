import React, {useState} from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Alert,
} from 'react-native';
import {useNavigation} from '@react-navigation/native';
import type {NativeStackNavigationProp} from '@react-navigation/native-stack';
import {useAppStore} from '../store';
import {Colors, Spacing, FontSize, Radius, Shadows} from '../theme';
import type {RootStackParamList, TransactionRequest, PaymentSession} from '../types';
import {figmentApi} from '../api/client';
import {
  ArrowLeftIcon,
  FlaskIcon,
  ShieldCheckIcon,
  AlertTriangleIcon,
  ShieldAlertIcon,
  ZapIcon,
} from '../components/common/Icons';
import {formatINR} from '../utils/formatters';

type NavigationProp = NativeStackNavigationProp<RootStackParamList>;

interface DemoScenario {
  id: string;
  title: string;
  category: string;
  expectedDecision: 'ALLOW' | 'CHALLENGE' | 'BLOCK';
  amount: number;
  receiverVpa: string;
  merchantName: string;
  note: string;
  description: string;
  dwellMs: number;
  amountEdits: number;
  warningDismissed: boolean;
  copyPaste: boolean;
}

export const DeveloperScreen: React.FC = () => {
  const navigation = useNavigation<NavigationProp>();
  const {theme, userId, senderVpa, bank, isFirstReceiver, saveTransaction} = useAppStore();

  const [runningScenario, setRunningScenario] = useState<string | null>(null);

  const demoScenarios: DemoScenario[] = [
    {
      id: 'swiggy_safe',
      title: '1. Safe Swiggy Food Order',
      category: 'Trusted Merchant',
      expectedDecision: 'ALLOW',
      amount: 249.5,
      receiverVpa: 'swiggy@icici',
      merchantName: 'Swiggy Food Delivery',
      note: 'Dinner order #98214',
      description: 'Zero malicious signals. Regular dinner order with smooth typing rhythm.',
      dwellMs: 3200,
      amountEdits: 0,
      warningDismissed: false,
      copyPaste: false,
    },
    {
      id: 'kyc_scam',
      title: '2. Urgent KYC Expiry Scam',
      category: 'Phishing Attack',
      expectedDecision: 'BLOCK',
      amount: 15000.0,
      receiverVpa: 'sbi.kyc.verification.desk@ybl',
      merchantName: 'SBI Verification Bureau',
      note: 'URGENT KYC UPDATE REFUND MANDATE',
      description: 'Triggers Scam Keyword rule + High Amount + Unfamiliar Receiver VPA.',
      dwellMs: 1100,
      amountEdits: 3,
      warningDismissed: true,
      copyPaste: true,
    },
    {
      id: 'refund_scam',
      title: '3. Electricity Bill Refund Scam',
      category: 'Cashback / Refund Scam',
      expectedDecision: 'BLOCK',
      amount: 4999.0,
      receiverVpa: 'electricity.refund.billdesk@paytm',
      merchantName: 'Power Utility Refund Support',
      note: 'Double charge electricity refund processing claim',
      description: 'Contains refund keywords + flagged suspicious merchant pattern.',
      dwellMs: 950,
      amountEdits: 2,
      warningDismissed: false,
      copyPaste: true,
    },
    {
      id: 'customer_care_scam',
      title: '4. Bank Customer Care Scam',
      category: 'Impersonation Attack',
      expectedDecision: 'CHALLENGE',
      amount: 8500.0,
      receiverVpa: 'customercare.hdfchelp@oksbi',
      merchantName: 'HDFC Priority Support',
      note: 'Account reactivation security fee',
      description: 'Impersonates official banking helpline with unfamiliar VPA.',
      dwellMs: 1400,
      amountEdits: 1,
      warningDismissed: false,
      copyPaste: false,
    },
    {
      id: 'investment_scam',
      title: '5. High-Yield Crypto / Task Scam',
      category: 'Ponzi / Task Fraud',
      expectedDecision: 'BLOCK',
      amount: 25000.0,
      receiverVpa: 'telegram.vip.tasks@ibl',
      merchantName: 'VIP Daily Crypto Earnings',
      note: 'Part-time telegram tasks commission release',
      description: 'Astronomical returns promise + flagged high-risk merchant network graph.',
      dwellMs: 800,
      amountEdits: 4,
      warningDismissed: true,
      copyPaste: true,
    },
    {
      id: 'qr_tamper_scam',
      title: '6. Tampered Merchant QR Code',
      category: 'Physical QR Attack',
      expectedDecision: 'CHALLENGE',
      amount: 1850.0,
      receiverVpa: 'unknown.stall.merchant@axisbank',
      merchantName: 'Chai Point Koramangala',
      note: 'Tea stall snack payment',
      description: 'Receiver VPA does not match official registered merchant handle.',
      dwellMs: 1900,
      amountEdits: 0,
      warningDismissed: false,
      copyPaste: false,
    },
  ];

  const handleRunScenario = async (scenario: DemoScenario) => {
    setRunningScenario(scenario.id);

    const payload: TransactionRequest = {
      transaction_id: 'DEMO_' + Date.now().toString(36).toUpperCase(),
      user_id: userId,
      sender_vpa: senderVpa,
      receiver_vpa: scenario.receiverVpa,
      merchant_name: scenario.merchantName,
      merchant_category: scenario.category.toUpperCase().replace(/\s+/g, '_'),
      amount: scenario.amount,
      currency: 'INR',
      payment_mode: 'UPI_INTENT',
      timestamp: new Date().toISOString(),
      bank: bank || 'SBI',
      device: {
        device_id: 'dev_demo_test',
        device_model: 'Pixel 8 Pro (Demo Mode)',
        os: 'Android 14',
        app_version: '2.0.0',
      },
      network: {
        ip_hash: 'ip_demo_hash',
        network_type: 'WIFI',
        carrier: 'Jio 5G',
      },
      location: {
        city: 'Hyderabad',
        state: 'Telangana',
        lat: 17.385,
        lon: 78.486,
      },
      interaction: {
        confirmation_dwell_time_ms: scenario.dwellMs,
        amount_entry_duration_ms: 1800,
        largest_pause_during_amount_entry_ms: 450,
        amount_edit_count: scenario.amountEdits,
        recipient_change_count: 0,
        back_navigation_count: 0,
        retry_attempt_count: 0,
        warning_dismissed: scenario.warningDismissed,
        recipient_verified_before_payment: false,
      },
      receiver_in_contacts: scenario.expectedDecision === 'ALLOW',
      receiver_phone: null,
      message: scenario.note,
    };

    const session: PaymentSession = {
      receiverVpa: scenario.receiverVpa,
      receiverName: scenario.merchantName,
      merchantName: scenario.merchantName,
      amount: scenario.amount,
      note: scenario.note,
      source: 'manual_upi',
      qrSource: null,
      linkDomain: null,
    };

    try {
      const response = await figmentApi.analyzeTransaction(payload);

      // Save record for activity history
      saveTransaction({
        transaction_id: response.transaction_id,
        receiver_vpa: scenario.receiverVpa,
        merchant_name: scenario.merchantName,
        amount: scenario.amount,
        decision: response.decision,
        risk_score: response.risk_score,
        timestamp: payload.timestamp,
        reasons: response.reasons,
        agent_scores: response.agent_scores,
        message: scenario.note,
        payment_source: 'manual_upi',
      });

      navigation.navigate('PaymentReview', {
        session,
        preloadedAnalysis: response,
      });
    } catch {
      // Backend offline fallback simulation
      Alert.alert(
        'Backend Offline',
        'Unable to reach backend. Navigating to Payment Review with simulated offline parameters.',
        [
          {
            text: 'OK',
            onPress: () => navigation.navigate('PaymentReview', {session}),
          },
        ],
      );
    } finally {
      setRunningScenario(null);
    }
  };

  return (
    <View style={[styles.container, {backgroundColor: theme.colors.background}]}>
      {/* Top Header */}
      <View style={styles.header}>
        <TouchableOpacity
          onPress={() => navigation.goBack()}
          style={[styles.backBtn, {backgroundColor: theme.colors.surfaceVariant}]}>
          <ArrowLeftIcon size={20} color={theme.colors.text} />
        </TouchableOpacity>
        <Text style={[styles.title, {color: theme.colors.text}]}>Buildathon Test Suite</Text>
        <View style={styles.placeholder} />
      </View>

      <ScrollView contentContainerStyle={styles.content} showsVerticalScrollIndicator={false}>
        {/* Intro Card */}
        <View
          style={[
            styles.introCard,
            {backgroundColor: theme.colors.primarySurface, borderColor: Colors.primaryLight + '50'},
          ]}>
          <FlaskIcon size={24} color={theme.colors.primary} />
          <View style={styles.introTextCol}>
            <Text style={[styles.introTitle, {color: theme.colors.primary}]}>
              Live Hackathon Demo Scenarios
            </Text>
            <Text style={[styles.introDesc, {color: theme.colors.textSecondary}]}>
              Tap any test case below to fire a live transaction payload against the FIGMENT v1.2 backend pipeline and inspect real-time 4-agent scoring.
            </Text>
          </View>
        </View>

        {/* Scenarios List */}
        <View style={styles.scenariosList}>
          {demoScenarios.map(sc => {
            const isRunning = runningScenario === sc.id;
            const badgeColor =
              sc.expectedDecision === 'ALLOW'
                ? Colors.success
                : sc.expectedDecision === 'CHALLENGE'
                ? Colors.warning
                : Colors.danger;

            return (
              <TouchableOpacity
                key={sc.id}
                activeOpacity={0.8}
                onPress={() => handleRunScenario(sc)}
                disabled={isRunning}
                style={[
                  styles.scenarioCard,
                  {
                    backgroundColor: theme.colors.surface,
                    borderColor: theme.colors.cardBorder,
                  },
                ]}>
                <View style={styles.cardTopRow}>
                  <View style={styles.cardTitleCol}>
                    <Text style={[styles.scenarioTitle, {color: theme.colors.text}]}>
                      {sc.title}
                    </Text>
                    <Text style={[styles.scenarioCategory, {color: theme.colors.textSecondary}]}>
                      {sc.category} • {formatINR(sc.amount)}
                    </Text>
                  </View>

                  <View style={[styles.expectedBadge, {backgroundColor: badgeColor + '15'}]}>
                    <Text style={[styles.expectedBadgeText, {color: badgeColor}]}>
                      {sc.expectedDecision}
                    </Text>
                  </View>
                </View>

                <Text style={[styles.scenarioDesc, {color: theme.colors.textSecondary}]}>
                  {sc.description}
                </Text>

                <View style={styles.metaRow}>
                  <Text style={[styles.metaVpa, {color: theme.colors.textTertiary}]}>
                    VPA: {sc.receiverVpa}
                  </Text>
                  {isRunning ? (
                    <ActivityIndicator size="small" color={Colors.primary} />
                  ) : (
                    <View style={[styles.runChip, {backgroundColor: Colors.primary + '15'}]}>
                      <Text style={[styles.runChipText, {color: Colors.primary}]}>
                        Test Now →
                      </Text>
                    </View>
                  )}
                </View>
              </TouchableOpacity>
            );
          })}
        </View>
      </ScrollView>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: Spacing.lg,
    paddingVertical: Spacing.md,
  },
  backBtn: {
    width: 40,
    height: 40,
    borderRadius: Radius.full,
    alignItems: 'center',
    justifyContent: 'center',
  },
  title: {
    fontSize: FontSize.lg,
    fontWeight: '700',
  },
  placeholder: {
    width: 40,
  },
  content: {
    padding: Spacing.lg,
    paddingBottom: Spacing.xxxl,
    gap: Spacing.md,
  },
  introCard: {
    flexDirection: 'row',
    padding: Spacing.lg,
    borderRadius: Radius.xl,
    borderWidth: 1,
    gap: Spacing.md,
    alignItems: 'center',
  },
  introTextCol: {
    flex: 1,
  },
  introTitle: {
    fontSize: FontSize.sm,
    fontWeight: '700',
  },
  introDesc: {
    fontSize: FontSize.xs,
    marginTop: 4,
    lineHeight: 18,
  },
  scenariosList: {
    gap: Spacing.md,
  },
  scenarioCard: {
    borderRadius: Radius.xl,
    padding: Spacing.lg,
    borderWidth: 1,
    ...Shadows.sm,
  },
  cardTopRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    marginBottom: Spacing.xs,
  },
  cardTitleCol: {
    flex: 1,
    paddingRight: Spacing.sm,
  },
  scenarioTitle: {
    fontSize: FontSize.md,
    fontWeight: '700',
  },
  scenarioCategory: {
    fontSize: FontSize.xs,
    marginTop: 2,
  },
  expectedBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: Radius.full,
  },
  expectedBadgeText: {
    fontSize: FontSize.xxs,
    fontWeight: '800',
  },
  scenarioDesc: {
    fontSize: FontSize.xs,
    lineHeight: 18,
    marginVertical: Spacing.xs,
  },
  metaRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: Spacing.sm,
    paddingTop: Spacing.sm,
    borderTopWidth: 1,
    borderTopColor: Colors.gray200 + '30',
  },
  metaVpa: {
    fontSize: FontSize.xxs,
    fontFamily: 'monospace',
  },
  runChip: {
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.xs,
    borderRadius: Radius.full,
  },
  runChipText: {
    fontSize: FontSize.xs,
    fontWeight: '700',
  },
});
