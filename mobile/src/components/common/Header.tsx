import React from 'react';
import {View, Text, StyleSheet, TouchableOpacity} from 'react-native';
import {useAppStore} from '../../store';
import {Colors, Spacing, FontSize, Radius} from '../../theme';
import {ShieldCheckIcon, AlertTriangleIcon, FlaskIcon} from './Icons';

interface HeaderProps {
  onDevPress?: () => void;
}

export const Header: React.FC<HeaderProps> = ({onDevPress}) => {
  const {userName, theme, backendOnline} = useAppStore();

  const getInitials = (name: string) => {
    return name
      .split(' ')
      .map(n => n[0])
      .slice(0, 2)
      .join('')
      .toUpperCase();
  };

  return (
    <View style={[styles.container, {backgroundColor: theme.colors.background}]}>
      {/* User Info Left */}
      <View style={styles.leftRow}>
        <View style={[styles.avatar, {backgroundColor: theme.colors.primarySurface}]}>
          <Text style={[styles.avatarText, {color: theme.colors.primary}]}>
            {getInitials(userName || 'User')}
          </Text>
        </View>
        <View style={styles.userInfo}>
          <Text style={[styles.greeting, {color: theme.colors.textSecondary}]}>Welcome back,</Text>
          <Text style={[styles.userName, {color: theme.colors.text}]}>{userName}</Text>
        </View>
      </View>

      {/* Right Badges */}
      <View style={styles.rightRow}>
        {/* Shield Status Chip */}
        <View
          style={[
            styles.shieldChip,
            {
              backgroundColor: backendOnline
                ? theme.colors.successLight
                : theme.colors.warningLight,
            },
          ]}>
          {backendOnline ? (
            <ShieldCheckIcon size={16} color={theme.colors.success} />
          ) : (
            <AlertTriangleIcon size={16} color={theme.colors.warning} />
          )}
          <Text
            style={[
              styles.shieldStatusText,
              {
                color: backendOnline
                  ? theme.colors.success
                  : theme.colors.warning,
              },
            ]}>
            {backendOnline ? 'Protected' : 'Offline'}
          </Text>
        </View>

        {/* Developer shortcut */}
        {onDevPress && (
          <TouchableOpacity
            style={[styles.devButton, {backgroundColor: theme.colors.surfaceVariant}]}
            onPress={onDevPress}
            activeOpacity={0.7}
            accessibilityLabel="Developer Test Scenarios">
            <FlaskIcon size={18} color={theme.colors.primary} />
          </TouchableOpacity>
        )}
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: Spacing.lg,
    paddingVertical: Spacing.md,
  },
  leftRow: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  avatar: {
    width: 44,
    height: 44,
    borderRadius: Radius.full,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 2,
    borderColor: Colors.primaryLight,
  },
  avatarText: {
    fontSize: FontSize.md,
    fontWeight: '700',
  },
  userInfo: {
    marginLeft: Spacing.md,
  },
  greeting: {
    fontSize: FontSize.xs,
    fontWeight: '500',
  },
  userName: {
    fontSize: FontSize.md,
    fontWeight: '700',
  },
  rightRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.sm,
  },
  shieldChip: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.xs + 2,
    borderRadius: Radius.full,
    gap: Spacing.xs,
  },
  shieldStatusText: {
    fontSize: FontSize.xs,
    fontWeight: '700',
  },
  devButton: {
    width: 36,
    height: 36,
    borderRadius: Radius.full,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
