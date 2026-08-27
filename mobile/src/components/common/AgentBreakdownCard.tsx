import React from 'react';
import {View, Text, StyleSheet} from 'react-native';
import {useAppStore} from '../../store';
import {Colors, Spacing, FontSize, Radius} from '../../theme';
import type {AgentScores} from '../../types';
import {CpuIcon, UserIcon, NetworkIcon} from './Icons';

interface AgentBreakdownCardProps {
  scores: AgentScores;
}

interface AgentItemProps {
  name: string;
  score: number;
  icon: React.ReactNode;
  accentColor: string;
  themeDark: boolean;
}

const AgentBar: React.FC<AgentItemProps> = ({
  name,
  score,
  icon,
  accentColor,
  themeDark,
}) => {
  const clamped = Math.min(100, Math.max(0, Math.round(score)));
  const barColor =
    clamped > 70 ? Colors.danger : clamped > 35 ? Colors.warning : accentColor;

  return (
    <View style={styles.agentRow}>
      {/* Icon & Label */}
      <View style={styles.labelRow}>
        <View style={[styles.iconBox, {backgroundColor: accentColor + '20'}]}>
          {icon}
        </View>
        <Text style={[styles.agentName, {color: themeDark ? Colors.white : Colors.gray800}]}>
          {name}
        </Text>
      </View>

      {/* Progress Bar & Score */}
      <View style={styles.barWrapper}>
        <View
          style={[
            styles.barTrack,
            {backgroundColor: themeDark ? Colors.gray800 : Colors.gray200},
          ]}>
          <View
            style={[
              styles.barFill,
              {
                width: `${clamped}%`,
                backgroundColor: barColor,
              },
            ]}
          />
        </View>
        <Text
          style={[
            styles.scoreText,
            {color: themeDark ? Colors.gray300 : Colors.gray700},
          ]}>
          {clamped}
        </Text>
      </View>
    </View>
  );
};

export const AgentBreakdownCard: React.FC<AgentBreakdownCardProps> = ({scores}) => {
  const {theme} = useAppStore();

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
          AI Agent Breakdown
        </Text>
        <Text style={[styles.subtitle, {color: theme.colors.textSecondary}]}>
          Pattern, Behavior & Network Signals
        </Text>
      </View>

      <View style={styles.barsContainer}>
        <AgentBar
          name="Pattern Agent"
          score={scores.pattern}
          icon={<CpuIcon size={16} color={Colors.agentPattern} />}
          accentColor={Colors.agentPattern}
          themeDark={theme.dark}
        />
        <AgentBar
          name="Behavior Agent"
          score={scores.behavior}
          icon={<UserIcon size={16} color={Colors.agentBehavior} />}
          accentColor={Colors.agentBehavior}
          themeDark={theme.dark}
        />
        <AgentBar
          name="Network Agent"
          score={scores.network}
          icon={<NetworkIcon size={16} color={Colors.agentNetwork} />}
          accentColor={Colors.agentNetwork}
          themeDark={theme.dark}
        />
      </View>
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
  barsContainer: {
    gap: Spacing.md,
  },
  agentRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  labelRow: {
    flexDirection: 'row',
    alignItems: 'center',
    width: '42%',
  },
  iconBox: {
    width: 28,
    height: 28,
    borderRadius: Radius.sm,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: Spacing.sm,
  },
  agentName: {
    fontSize: FontSize.sm,
    fontWeight: '600',
  },
  barWrapper: {
    flexDirection: 'row',
    alignItems: 'center',
    width: '54%',
    gap: Spacing.sm,
  },
  barTrack: {
    flex: 1,
    height: 8,
    borderRadius: Radius.full,
    overflow: 'hidden',
  },
  barFill: {
    height: '100%',
    borderRadius: Radius.full,
  },
  scoreText: {
    width: 28,
    fontSize: FontSize.xs,
    fontWeight: '700',
    textAlign: 'right',
  },
});
