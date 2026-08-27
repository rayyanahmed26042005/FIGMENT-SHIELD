import React, {useState, useEffect} from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Alert,
} from 'react-native';
import {useNavigation, useRoute, RouteProp} from '@react-navigation/native';
import type {NativeStackNavigationProp} from '@react-navigation/native-stack';
import {useAppStore} from '../store';
import {Colors, Spacing, FontSize, Radius, Shadows} from '../theme';
import type {
  RootStackParamList,
  TransactionRequest,
  FraudAnalysisResponse,
  TransactionRecord,
} from '../types';
import {figmentApi} from '../api/client';
import {telemetry} from '../utils/telemetry';
import {formatINR} from '../utils/formatters';
import {
  getDeviceInfoPayload,
  getNetworkInfoPayload,
  getLocationPayload,
} from '../native/DeviceHelpers';
import {notificationService} from '../services/notificationService';
import {ArrowLeftIcon, LockIcon, ShieldCheckIcon, UserIcon} from '../components/common/Icons';
import {RiskMeter} from '../components/common/RiskMeter';
import {AgentBreakdownCard} from '../components/common/AgentBreakdownCard';
import {FraudReasonsCard} from '../components/common/FraudReasonsCard';
import {Button} from '../components/common/Button';

type NavigationProp = NativeStackNavigationProp<RootStackParamList>;
type RouteProps = RouteProp<RootStackParamList, 'PaymentReview'>;

export const PaymentReviewScreen: React.FC = () => {
  const navigation = useNavigation<NavigationProp>();
  const route = useRoute<RouteProps>();
  const {session, telemetryData, preloadedAnalysis} = route.params;

  const {
    userId,
    senderVpa,
    bank,
    isFirstReceiver,
    addToReceiverHistory,
    saveTransaction,
    theme,
  } = useAppStore();

  const [analyzing, setAnalyzing] = useState(false);
  const [analysisResult, setAnalysisResult] = useState<FraudAnalysisResponse | null>(
    preloadedAnalysis || null,
  );

  useEffect(() => {
    // If we have preloaded analysis from Developer screen, we keep it
    if (preloadedAnalysis) {
      setAnalysisResult(preloadedAnalysis);
    }
  }, [preloadedAnalysis]);

  const handlePayPress = async () => {
    if (analysisResult) {
      // Already analyzed -> Route to Decision Screen or App selector
      navigation.navigate('Decision', {
        decision: analysisResult.decision,
        response: analysisResult,
        session,
      });
      return;
    }

    setAnalyzing(true);
    const interactionInfo = telemetryData || telemetry.getInteractionInfo();
    const isFirst = isFirstReceiver(session.receiverVpa);

    try {
      const device = await getDeviceInfoPayload();
      const network = await getNetworkInfoPayload();
      const location = await getLocationPayload();

      const payload: TransactionRequest = {
        transaction_id: 'TXN_' + Date.now().toString(36).toUpperCase(),
        user_id: userId,
        sender_vpa: senderVpa,
        receiver_vpa: session.receiverVpa,
        merchant_name: session.merchantName || session.receiverName || 'Merchant',
        merchant_category: session.source === 'payment_link' ? 'PAYMENT_GATEWAY' : 'GENERAL',
        amount: session.amount,
        currency: 'INR',
        payment_mode: 'UPI_INTENT',
        timestamp: new Date().toISOString(),
        bank: bank || 'SBI',
        device,
        network,
        location,
        interaction: interactionInfo,
        receiver_in_contacts: !isFirst,
        receiver_phone: null,
        message: session.note || '',
      };

      const result = await figmentApi.analyzeTransaction(payload);
      setAnalysisResult(result);

      // Save transaction record to local history
      const txRecord: TransactionRecord = {
        transaction_id: result.transaction_id,
        receiver_vpa: session.receiverVpa,
        merchant_name: session.merchantName || session.receiverName,
        amount: session.amount,
        decision: result.decision,
        risk_score: result.risk_score,
        timestamp: payload.timestamp,
        reasons: result.reasons,
        agent_scores: result.agent_scores,
        message: session.note,
        payment_source: session.source,
      };
      saveTransaction(txRecord);
      addToReceiverHistory(session.receiverVpa);

      // Local notifications for high risk
      if (result.decision === 'BLOCK') {
        notificationService.sendBlockedPaymentAlert(session.amount, session.receiverVpa);
      }

      // Navigate to Decision Screen
      navigation.navigate('Decision', {
        decision: result.decision,
        response: result,
        session,
      });
    } catch {
      // A payment must never bypass the risk decision. The payment-app picker is
      // deliberately reachable only from DecisionScreen after a successful
      // backend analysis.
      Alert.alert(
        'Shield Offline',
        'Unable to connect to the FIGMENT AI backend. This payment has not been screened, so it cannot be sent yet. Check the backend URL and retry.',
        [
          {text: 'Cancel', style: 'cancel'},
          {text: 'Retry', onPress: () => handlePayPress()},
        ],
      );
    } finally {
      setAnalyzing(false);
    }
  };

  const getSourceLabel = () => {
    switch (session.source) {
      case 'qr_scan':
        return 'QR Code Payment';
      case 'payment_link':
        return 'Payment Link';
      case 'deep_link':
        return 'App Deep Link';
      default:
        return 'Manual Transfer';
    }
  };

  return (
    <View style={[styles.container, {backgroundColor: theme.colors.background}]}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity
          onPress={() => navigation.goBack()}
          style={[styles.backBtn, {backgroundColor: theme.colors.surfaceVariant}]}>
          <ArrowLeftIcon size={20} color={theme.colors.text} />
        </TouchableOpacity>
        <Text style={[styles.title, {color: theme.colors.text}]}>Payment Safety Review</Text>
        <View style={styles.placeholder} />
      </View>

      <ScrollView contentContainerStyle={styles.content} showsVerticalScrollIndicator={false}>
        {/* Merchant & Amount Hero Card */}
        <View
          style={[
            styles.heroCard,
            {backgroundColor: theme.colors.surface, borderColor: theme.colors.cardBorder},
          ]}>
          <View style={[styles.merchantAvatar, {backgroundColor: theme.colors.primarySurface}]}>
            <Text style={[styles.merchantAvatarText, {color: theme.colors.primary}]}>
              {(session.merchantName || session.receiverVpa).charAt(0).toUpperCase()}
            </Text>
          </View>

          <Text style={[styles.merchantName, {color: theme.colors.text}]}>
            {session.merchantName || session.receiverName}
          </Text>
          <Text style={[styles.receiverVpa, {color: theme.colors.textSecondary}]}>
            {session.receiverVpa}
          </Text>

          <Text style={[styles.heroAmount, {color: theme.colors.text}]}>
            {formatINR(session.amount)}
          </Text>

          {session.note ? (
            <View
              style={[
                styles.noteChip,
                {backgroundColor: theme.dark ? Colors.gray800 : Colors.gray100},
              ]}>
              <Text style={[styles.noteText, {color: theme.colors.textSecondary}]}>
                "{session.note}"
              </Text>
            </View>
          ) : null}

          <View style={styles.sourceTagRow}>
            <View
              style={[
                styles.sourceTag,
                {backgroundColor: theme.dark ? Colors.gray800 : Colors.gray100},
              ]}>
              <Text style={[styles.sourceTagText, {color: theme.colors.textSecondary}]}>
                Source: {getSourceLabel()}
              </Text>
            </View>
          </View>
        </View>

        {/* AI Risk Score Meter if analyzed */}
        {analysisResult ? (
          <>
            <RiskMeter score={analysisResult.risk_score} />
            <AgentBreakdownCard scores={analysisResult.agent_scores} />
            <FraudReasonsCard
              reasons={analysisResult.reasons}
              rulesTriggered={analysisResult.rules_triggered}
            />
          </>
        ) : (
          /* Pre-Analysis Shield Security Banner */
          <View
            style={[
              styles.preAnalysisCard,
              {
                backgroundColor: theme.colors.primarySurface,
                borderColor: Colors.primaryLight + '50',
              },
            ]}>
            <ShieldCheckIcon size={28} color={theme.colors.primary} />
            <View style={styles.preAnalysisTextCol}>
              <Text style={[styles.preAnalysisTitle, {color: theme.colors.primary}]}>
                Ready for AI Risk Screening
              </Text>
              <Text style={[styles.preAnalysisDesc, {color: theme.colors.textSecondary}]}>
                Tapping PAY NOW will check payment behaviour, suspicious messages, and receiver-reputation signals.
              </Text>
            </View>
          </View>
        )}

        {/* Action Buttons */}
        <View style={styles.actionButtons}>
          <Button
            title={analysisResult ? 'View Decision Details' : 'PAY NOW'}
            onPress={handlePayPress}
            loading={analyzing}
            variant="primary"
          />

          <TouchableOpacity
            onPress={() => navigation.goBack()}
            style={styles.cancelButton}>
            <Text style={[styles.cancelText, {color: theme.colors.textSecondary}]}>
              Cancel Payment
            </Text>
          </TouchableOpacity>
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
  },
  heroCard: {
    alignItems: 'center',
    padding: Spacing.xl,
    borderRadius: Radius.xxl,
    borderWidth: 1,
    ...Shadows.sm,
    marginBottom: Spacing.md,
  },
  merchantAvatar: {
    width: 60,
    height: 60,
    borderRadius: Radius.full,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: Spacing.sm,
  },
  merchantAvatarText: {
    fontSize: FontSize.xxl,
    fontWeight: '800',
  },
  merchantName: {
    fontSize: FontSize.lg,
    fontWeight: '700',
  },
  receiverVpa: {
    fontSize: FontSize.xs,
    marginTop: 2,
  },
  heroAmount: {
    fontSize: FontSize.hero,
    fontWeight: '800',
    marginTop: Spacing.md,
    letterSpacing: -1,
  },
  noteChip: {
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.xs,
    borderRadius: Radius.full,
    marginTop: Spacing.sm,
  },
  noteText: {
    fontSize: FontSize.xs,
    fontStyle: 'italic',
  },
  sourceTagRow: {
    marginTop: Spacing.md,
  },
  sourceTag: {
    paddingHorizontal: Spacing.md,
    paddingVertical: 4,
    borderRadius: Radius.full,
  },
  sourceTagText: {
    fontSize: FontSize.xxs,
    fontWeight: '600',
    textTransform: 'uppercase',
  },
  preAnalysisCard: {
    flexDirection: 'row',
    padding: Spacing.lg,
    borderRadius: Radius.xl,
    borderWidth: 1,
    gap: Spacing.md,
    marginVertical: Spacing.md,
    alignItems: 'center',
  },
  preAnalysisTextCol: {
    flex: 1,
  },
  preAnalysisTitle: {
    fontSize: FontSize.sm,
    fontWeight: '700',
  },
  preAnalysisDesc: {
    fontSize: FontSize.xs,
    marginTop: 4,
    lineHeight: 18,
  },
  actionButtons: {
    marginTop: Spacing.lg,
    gap: Spacing.md,
  },
  cancelButton: {
    paddingVertical: Spacing.sm,
    alignItems: 'center',
  },
  cancelText: {
    fontSize: FontSize.sm,
    fontWeight: '600',
  },
});
