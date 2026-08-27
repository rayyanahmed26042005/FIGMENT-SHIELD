import React from 'react';
import {View, Text, StyleSheet} from 'react-native';
import {useAppStore} from '../../store';
import {Colors, Spacing, FontSize, Radius} from '../../theme';
import type {ReasonDetail} from '../../types';
import {AlertTriangleIcon, CheckCircleIcon, ZapIcon, ShieldAlertIcon} from './Icons';

interface FraudReasonsCardProps {
  reasons: ReasonDetail[];
  rulesTriggered?: string[];
}

export const FraudReasonsCard: React.FC<FraudReasonsCardProps> = ({
  reasons,
  rulesTriggered = [],
}) => {
  const {theme} = useAppStore();

  const getReasonIcon = (text: string, agent: string) => {
    const lower = (text + ' ' + agent).toLowerCase();
    if (lower.includes('safe') || lower.includes('trusted') || lower.includes('normal')) {
      return <CheckCircleIcon size={16} color={Colors.success} />;
    }
    if (lower.includes('blacklist') || lower.includes('scam') || lower.includes('fraud')) {
      return <ShieldAlertIcon size={16} color={Colors.danger} />;
    }
    if (lower.includes('keyword') || lower.includes('late') || lower.includes('amount')) {
      return <ZapIcon size={16} color={Colors.warning} />;
    }
    return <AlertTriangleIcon size={16} color={Colors.warning} />;
  };

  const getAgentTagColor = (agent: string) => {
    const a = agent.toLowerCase();
    if (a.includes('pattern')) return Colors.agentPattern;
    if (a.includes('behavior')) return Colors.agentBehavior;
    if (a.includes('network')) return Colors.agentNetwork;
    if (a.includes('biometric')) return Colors.agentBiometric;
    return Colors.primary;
  };

  if (!reasons || reasons.length === 0) {
    return (
      <View
        style={[
          styles.card,
          {
            backgroundColor: theme.colors.card,
            borderColor: theme.colors.cardBorder,
          },
        ]}>
        <View style={styles.emptyRow}>
          <CheckCircleIcon size={20} color={Colors.success} />
          <Text style={[styles.emptyText, {color: theme.colors.textSecondary}]}>
            No abnormal risk factors detected. Transaction looks safe.
          </Text>
        </View>
      </View>
    );
  }

  return (
    <View
      style={[
        styles.card,
        {
          backgroundColor: theme.colors.card,
          borderColor: theme.colors.cardBorder,
        },
      ]}>
      <View style={styles.header}>
        <Text style={[styles.title, {color: theme.colors.text}]}>
          Risk Signals & Insights
        </Text>
        <Text style={[styles.subtitle, {color: theme.colors.textSecondary}]}>
          Explainable AI security assessment
        </Text>
      </View>

      <View style={styles.reasonsList}>
        {reasons.map((item, index) => {
          const tagColor = getAgentTagColor(item.agent);
          return (
            <View
              key={`reason-${index}`}
              style={[
                styles.reasonItem,
                {backgroundColor: theme.dark ? Colors.gray800 : Colors.gray50},
              ]}>
              <View style={styles.iconCol}>{getReasonIcon(item.reason, item.agent)}</View>

              <View style={styles.contentCol}>
                <View style={styles.tagRow}>
                  <View style={[styles.tag, {backgroundColor: tagColor + '20'}]}>
                    <Text style={[styles.tagText, {color: tagColor}]}>
                      {item.agent} Agent
                    </Text>
                  </View>
                </View>
                <Text style={[styles.reasonText, {color: theme.colors.text}]}>
                  {item.reason}
                </Text>
              </View>
            </View>
          );
        })}
      </View>

      {/* Rules Triggered Pills */}
      {rulesTriggered.length > 0 && (
        <View style={styles.rulesSection}>
          <Text style={[styles.rulesHeader, {color: theme.colors.textSecondary}]}>
            Rules Evaluated:
          </Text>
          <View style={styles.rulesPillContainer}>
            {rulesTriggered.map((rule, idx) => (
              <View
                key={`rule-${idx}`}
                style={[
                  styles.rulePill,
                  {backgroundColor: theme.dark ? Colors.gray800 : Colors.gray200},
                ]}>
                <Text style={[styles.rulePillText, {color: theme.colors.textSecondary}]}>
                  {rule.replace(/_/g, ' ')}
                </Text>
              </View>
            ))}
          </View>
        </View>
      )}
    </View>
  );
};

const styles = StyleSheet.create({
  card: {
    borderRadius: Radius.xl,
    padding: Spacing.lg,
    borderWidth: 1,
    marginVertical: Spacing.sm,
  },
  header: {
    marginBottom: Spacing.md,
  },
  title: {
    fontSize: FontSize.md,
    fontWeight: '700',
  },
  subtitle: {
    fontSize: FontSize.xs,
    marginTop: 2,
  },
  emptyRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.md,
  },
  emptyText: {
    fontSize: FontSize.sm,
    flex: 1,
  },
  reasonsList: {
    gap: Spacing.sm,
  },
  reasonItem: {
    flexDirection: 'row',
    padding: Spacing.md,
    borderRadius: Radius.lg,
    alignItems: 'flex-start',
  },
  iconCol: {
    marginRight: Spacing.md,
    marginTop: 2,
  },
  contentCol: {
    flex: 1,
  },
  tagRow: {
    flexDirection: 'row',
    marginBottom: 4,
  },
  tag: {
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: Radius.xs,
  },
  tagText: {
    fontSize: FontSize.xxs,
    fontWeight: '700',
    textTransform: 'uppercase',
  },
  reasonText: {
    fontSize: FontSize.sm,
    fontWeight: '500',
    lineHeight: 18,
  },
  rulesSection: {
    marginTop: Spacing.md,
    paddingTop: Spacing.sm,
    borderTopWidth: 1,
    borderTopColor: Colors.gray200 + '40',
  },
  rulesHeader: {
    fontSize: FontSize.xxs,
    fontWeight: '600',
    textTransform: 'uppercase',
    marginBottom: 6,
  },
  rulesPillContainer: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
  },
  rulePill: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: Radius.sm,
  },
  rulePillText: {
    fontSize: FontSize.xxs,
    fontWeight: '600',
  },
});
