import React, {useState} from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  Alert,
  Linking,
} from 'react-native';
import {useNavigation, useRoute, RouteProp} from '@react-navigation/native';
import type {NativeStackNavigationProp} from '@react-navigation/native-stack';
import {useAppStore} from '../store';
import {Colors, Spacing, FontSize, Radius, Shadows} from '../theme';
import type {RootStackParamList} from '../types';
import {figmentApi} from '../api/client';
import {formatINR} from '../utils/formatters';
import {
  CheckCircleIcon,
  AlertTriangleIcon,
  XCircleIcon,
  ShieldCheckIcon,
  ShieldAlertIcon,
  CheckIcon,
  LockIcon,
} from '../components/common/Icons';
import {RiskMeter} from '../components/common/RiskMeter';
import {AgentBreakdownCard} from '../components/common/AgentBreakdownCard';
import {FraudReasonsCard} from '../components/common/FraudReasonsCard';
import {Button, HoldButton} from '../components/common/Button';
import {UpiAppBottomSheet} from '../components/sheets/UpiAppBottomSheet';

type NavigationProp = NativeStackNavigationProp<RootStackParamList>;
type RouteProps = RouteProp<RootStackParamList, 'Decision'>;

export const DecisionScreen: React.FC = () => {
  const navigation = useNavigation<NavigationProp>();
  const route = useRoute<RouteProps>();
  const {decision, response, session} = route.params;
  const {theme, setWarningDismissed} = useAppStore();

  const [understoodRisk, setUnderstoodRisk] = useState(false);
  const [showUpiPicker, setShowUpiPicker] = useState(false);
  const [reportingScam, setReportingScam] = useState(false);

  const handleReportScam = async () => {
    setReportingScam(true);
    try {
      await figmentApi.reportFraud(response.transaction_id, 'USER_REPORTED_HIGH_RISK');
      Alert.alert(
        'Scam Reported',
        'Thank you. This receiver VPA has been flagged for fraud investigation.',
        [{text: 'OK', onPress: () => navigation.navigate('MainTabs', {screen: 'Home'})}],
      );
    } catch {
      Alert.alert(
        'Feedback Recorded',
        'Thank you for reporting. Your input helps protect the community.',
        [{text: 'OK', onPress: () => navigation.navigate('MainTabs', {screen: 'Home'})}],
      );
    } finally {
      setReportingScam(false);
    }
  };

  const handleProceed = async () => {
    setWarningDismissed(true);
    if (session.paymentUrl) {
      try {
        const canOpen = await Linking.canOpenURL(session.paymentUrl);
        if (!canOpen) {
          throw new Error('Payment link cannot be opened');
        }
        await Linking.openURL(session.paymentUrl);
        navigation.navigate('MainTabs', {screen: 'Activity'});
      } catch {
        Alert.alert(
          'Unable to open Razorpay checkout',
          'The payment link could not be opened. Check the link and your internet connection, then try again.',
        );
      }
      return;
    }
    setShowUpiPicker(true);
  };

  // Dynamic Decision Theme
  const isAllow = decision === 'ALLOW';
  const isChallenge = decision === 'CHALLENGE';
  const isBlock = decision === 'BLOCK';

  const themeBg = isAllow
    ? theme.dark
      ? '#022C22'
      : '#ECFDF5'
    : isChallenge
    ? theme.dark
      ? '#451A03'
      : '#FFFBEB'
    : theme.dark
    ? '#450A0A'
    : '#FEF2F2';

  const headerColor = isAllow
    ? Colors.success
    : isChallenge
    ? Colors.warning
    : Colors.danger;

  return (
    <View style={[styles.container, {backgroundColor: themeBg}]}>
      <ScrollView contentContainerStyle={styles.content} showsVerticalScrollIndicator={false}>
        {/* Decision Icon & Header */}
        <View style={styles.headerSection}>
          <View
            style={[
              styles.iconCircle,
              {backgroundColor: headerColor + '20', borderColor: headerColor},
            ]}>
            {isAllow ? (
              <ShieldCheckIcon size={44} color={Colors.success} />
            ) : isChallenge ? (
              <AlertTriangleIcon size={44} color={Colors.warning} />
            ) : (
              <ShieldAlertIcon size={44} color={Colors.danger} />
            )}
          </View>

          <Text style={[styles.decisionTitle, {color: theme.colors.text}]}>
            {isAllow
              ? 'Payment Looks Safe'
              : isChallenge
              ? 'Suspicious Payment'
              : 'High-Risk Payment Detected'}
          </Text>

          <Text style={[styles.decisionSub, {color: theme.colors.textSecondary}]}>
            {isAllow
              ? 'FIGMENT AI found zero malicious signals for this transaction.'
              : isChallenge
              ? 'Unusual activity or unfamiliar receiver detected. Please verify before continuing.'
              : 'FIGMENT identified critical scam vectors associated with this payment request.'}
          </Text>
        </View>

        {/* Transaction Summary Card */}
        <View
          style={[
            styles.summaryCard,
            {backgroundColor: theme.colors.surface, borderColor: theme.colors.cardBorder},
          ]}>
          <View style={styles.summaryRow}>
            <Text style={[styles.summaryLabel, {color: theme.colors.textSecondary}]}>
              Receiver
            </Text>
            <Text style={[styles.summaryValue, {color: theme.colors.text}]}>
              {session.receiverName || session.receiverVpa}
            </Text>
          </View>

          <View style={styles.summaryRow}>
            <Text style={[styles.summaryLabel, {color: theme.colors.textSecondary}]}>
              UPI ID
            </Text>
            <Text style={[styles.summaryValue, {color: theme.colors.textSecondary}]}>
              {session.receiverVpa}
            </Text>
          </View>

          <View style={styles.summaryRow}>
            <Text style={[styles.summaryLabel, {color: theme.colors.textSecondary}]}>
              Amount
            </Text>
            <Text style={[styles.summaryAmount, {color: headerColor}]}>
              {formatINR(session.amount)}
            </Text>
          </View>
        </View>

        {/* Risk Meter & Breakdowns */}
        <RiskMeter score={response.risk_score} />
        <AgentBreakdownCard scores={response.agent_scores} />
        <FraudReasonsCard
          reasons={response.reasons}
          rulesTriggered={response.rules_triggered}
        />

        {/* Specific Decision Action Controls */}
        <View style={styles.actionControls}>
          {isAllow && (
            <Button
              title={session.paymentUrl ? 'Open Secure Razorpay Checkout' : 'Continue with UPI App'}
              onPress={handleProceed}
              variant="success"
              style={styles.actionBtn}
            />
          )}

          {isChallenge && (
            <View style={styles.challengeContainer}>
              {/* Checkbox */}
              <TouchableOpacity
                activeOpacity={0.8}
                onPress={() => setUnderstoodRisk(!understoodRisk)}
                style={[
                  styles.checkboxRow,
                  {
                    backgroundColor: theme.colors.surface,
                    borderColor: understoodRisk ? Colors.warning : theme.colors.cardBorder,
                  },
                ]}>
                <View
                  style={[
                    styles.checkbox,
                    {
                      borderColor: understoodRisk ? Colors.warning : Colors.gray400,
                      backgroundColor: understoodRisk ? Colors.warning : 'transparent',
                    },
                  ]}>
                  {understoodRisk && <CheckIcon size={14} color={Colors.white} />}
                </View>
                <Text style={[styles.checkboxLabel, {color: theme.colors.text}]}>
                  I understand the risk and have verified the receiver personally.
                </Text>
              </TouchableOpacity>

              <Button
                title={session.paymentUrl ? 'Open Secure Razorpay Checkout' : 'Proceed to UPI App'}
                disabled={!understoodRisk}
                onPress={handleProceed}
                variant="primary"
                style={styles.actionBtn}
              />
            </View>
          )}

          {isBlock && (
            <View style={styles.blockContainer}>
              <Text style={[styles.blockWarningNote, {color: Colors.danger}]}>
                Security Alert: Proceeding may lead to irreversible financial loss.
              </Text>

              {/* 2-Second Hold Button */}
              <HoldButton
                title="PROCEED ANYWAY"
                onHoldComplete={handleProceed}
                holdDurationMs={2000}
              />

              <Button
                title="Report Scam & Help Protect Others"
                onPress={handleReportScam}
                loading={reportingScam}
                variant="outline"
                style={styles.reportBtn}
              />
            </View>
          )}

          {/* Cancel Button */}
          <TouchableOpacity
            onPress={() => navigation.navigate('MainTabs', {screen: 'Home'})}
            style={styles.cancelLink}>
            <Text style={[styles.cancelLinkText, {color: theme.colors.textSecondary}]}>
              Cancel and Return Home
            </Text>
          </TouchableOpacity>
        </View>
      </ScrollView>

      {/* UPI App Bottom Sheet */}
      <UpiAppBottomSheet
        visible={showUpiPicker}
        session={session}
        onClose={() => setShowUpiPicker(false)}
        onAppLaunched={() => {
          navigation.navigate('MainTabs', {screen: 'Activity'});
        }}
      />
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
  },
  content: {
    padding: Spacing.lg,
    paddingTop: Spacing.xxl,
    paddingBottom: Spacing.xxxl,
  },
  headerSection: {
    alignItems: 'center',
    marginBottom: Spacing.lg,
  },
  iconCircle: {
    width: 80,
    height: 80,
    borderRadius: Radius.full,
    borderWidth: 2,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: Spacing.md,
  },
  decisionTitle: {
    fontSize: FontSize.xxl,
    fontWeight: '800',
    textAlign: 'center',
  },
  decisionSub: {
    fontSize: FontSize.xs,
    textAlign: 'center',
    marginTop: Spacing.xs,
    lineHeight: 18,
    paddingHorizontal: Spacing.md,
  },
  summaryCard: {
    borderRadius: Radius.xl,
    padding: Spacing.lg,
    borderWidth: 1,
    gap: Spacing.sm,
    marginBottom: Spacing.md,
    ...Shadows.sm,
  },
  summaryRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  summaryLabel: {
    fontSize: FontSize.xs,
    fontWeight: '600',
  },
  summaryValue: {
    fontSize: FontSize.xs,
    fontWeight: '700',
  },
  summaryAmount: {
    fontSize: FontSize.xl,
    fontWeight: '800',
  },
  actionControls: {
    marginTop: Spacing.xl,
    gap: Spacing.md,
  },
  actionBtn: {
    width: '100%',
  },
  challengeContainer: {
    gap: Spacing.md,
  },
  checkboxRow: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: Spacing.md,
    borderRadius: Radius.lg,
    borderWidth: 1.5,
    gap: Spacing.md,
  },
  checkbox: {
    width: 22,
    height: 22,
    borderRadius: Radius.xs,
    borderWidth: 2,
    alignItems: 'center',
    justifyContent: 'center',
  },
  checkboxLabel: {
    fontSize: FontSize.xs,
    fontWeight: '600',
    flex: 1,
    lineHeight: 18,
  },
  blockContainer: {
    gap: Spacing.md,
  },
  blockWarningNote: {
    fontSize: FontSize.xs,
    fontWeight: '700',
    textAlign: 'center',
    marginBottom: 4,
  },
  reportBtn: {
    borderColor: Colors.danger,
  },
  cancelLink: {
    paddingVertical: Spacing.sm,
    alignItems: 'center',
  },
  cancelLinkText: {
    fontSize: FontSize.sm,
    fontWeight: '600',
  },
});
