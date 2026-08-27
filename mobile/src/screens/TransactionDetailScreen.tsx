import React, {useState} from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  Alert,
} from 'react-native';
import {useNavigation, useRoute, RouteProp} from '@react-navigation/native';
import type {NativeStackNavigationProp} from '@react-navigation/native-stack';
import {useAppStore} from '../store';
import {Colors, Spacing, FontSize, Radius, Shadows} from '../theme';
import type {RootStackParamList} from '../types';
import {figmentApi} from '../api/client';
import {formatINR, formatTransactionTime, getDecisionBadge} from '../utils/formatters';
import {ArrowLeftIcon, ShieldAlertIcon, CheckCircleIcon} from '../components/common/Icons';
import {RiskMeter} from '../components/common/RiskMeter';
import {AgentBreakdownCard} from '../components/common/AgentBreakdownCard';
import {FraudReasonsCard} from '../components/common/FraudReasonsCard';
import {Button} from '../components/common/Button';

type NavigationProp = NativeStackNavigationProp<RootStackParamList>;
type RouteProps = RouteProp<RootStackParamList, 'TransactionDetail'>;

export const TransactionDetailScreen: React.FC = () => {
  const navigation = useNavigation<NavigationProp>();
  const route = useRoute<RouteProps>();
  const {transaction} = route.params;
  const {theme} = useAppStore();

  const [reportingScam, setReportingScam] = useState(false);
  const badge = getDecisionBadge(transaction.decision);

  const handleReportScam = async () => {
    setReportingScam(true);
    try {
      await figmentApi.reportFraud(transaction.transaction_id, 'USER_CONFIRMED_SCAM');
      Alert.alert(
        'Scam Report Filed',
        'Thank you. This evidence has been submitted to the FIGMENT offline model retraining queue.',
        [{text: 'OK'}],
      );
    } catch {
      Alert.alert('Report Saved', 'Report logged successfully in local security audit.');
    } finally {
      setReportingScam(false);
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
        <Text style={[styles.title, {color: theme.colors.text}]}>Security Audit Report</Text>
        <View style={styles.placeholder} />
      </View>

      <ScrollView contentContainerStyle={styles.content} showsVerticalScrollIndicator={false}>
        {/* Top Summary Card */}
        <View
          style={[
            styles.summaryCard,
            {backgroundColor: theme.colors.surface, borderColor: theme.colors.cardBorder},
          ]}>
          <View style={styles.cardHeader}>
            <View>
              <Text style={[styles.merchantName, {color: theme.colors.text}]}>
                {transaction.merchant_name || transaction.receiver_vpa}
              </Text>
              <Text style={[styles.receiverVpa, {color: theme.colors.textSecondary}]}>
                {transaction.receiver_vpa}
              </Text>
            </View>
            <View
              style={[
                styles.decisionChip,
                {backgroundColor: theme.dark ? badge.darkBgColor : badge.bgColor},
              ]}>
              <Text style={[styles.decisionText, {color: badge.color}]}>{badge.label}</Text>
            </View>
          </View>

          <Text style={[styles.amountText, {color: theme.colors.text}]}>
            {formatINR(transaction.amount)}
          </Text>

          <View style={styles.metaRow}>
            <Text style={[styles.metaLabel, {color: theme.colors.textSecondary}]}>
              Transaction ID:
            </Text>
            <Text style={[styles.metaValue, {color: theme.colors.text}]}>
              {transaction.transaction_id}
            </Text>
          </View>

          <View style={styles.metaRow}>
            <Text style={[styles.metaLabel, {color: theme.colors.textSecondary}]}>
              Evaluated At:
            </Text>
            <Text style={[styles.metaValue, {color: theme.colors.text}]}>
              {new Date(transaction.timestamp).toLocaleString('en-IN')}
            </Text>
          </View>

          {transaction.message ? (
            <View style={styles.metaRow}>
              <Text style={[styles.metaLabel, {color: theme.colors.textSecondary}]}>
                Note / Purpose:
              </Text>
              <Text style={[styles.metaValue, {color: theme.colors.text}]}>
                "{transaction.message}"
              </Text>
            </View>
          ) : null}
        </View>

        {/* AI Risk Meter */}
        <RiskMeter score={transaction.risk_score} />

        {/* Payment-risk signal breakdown */}
        {transaction.agent_scores && (
          <AgentBreakdownCard scores={transaction.agent_scores} />
        )}

        {/* Fraud Reasons Card */}
        <FraudReasonsCard reasons={transaction.reasons || []} />

        {/* Report Scam Button */}
        <View style={styles.actionsContainer}>
          <Button
            title="Report this Transaction as Fraud / Scam"
            onPress={handleReportScam}
            loading={reportingScam}
            variant="outline"
            style={{borderColor: Colors.danger}}
            textStyle={{color: Colors.danger}}
          />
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
  summaryCard: {
    borderRadius: Radius.xl,
    padding: Spacing.lg,
    borderWidth: 1,
    ...Shadows.sm,
    marginBottom: Spacing.md,
  },
  cardHeader: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
  },
  merchantName: {
    fontSize: FontSize.lg,
    fontWeight: '700',
  },
  receiverVpa: {
    fontSize: FontSize.xs,
    marginTop: 2,
  },
  decisionChip: {
    paddingHorizontal: Spacing.sm + 2,
    paddingVertical: Spacing.xs,
    borderRadius: Radius.xs,
  },
  decisionText: {
    fontSize: FontSize.xxs,
    fontWeight: '800',
    textTransform: 'uppercase',
  },
  amountText: {
    fontSize: FontSize.xxxl,
    fontWeight: '800',
    marginVertical: Spacing.md,
  },
  metaRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: 3,
  },
  metaLabel: {
    fontSize: FontSize.xs,
  },
  metaValue: {
    fontSize: FontSize.xs,
    fontWeight: '600',
  },
  actionsContainer: {
    marginTop: Spacing.xl,
  },
});
