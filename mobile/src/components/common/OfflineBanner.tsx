import React, {useState} from 'react';
import {View, Text, StyleSheet, TouchableOpacity, ActivityIndicator} from 'react-native';
import {useAppStore} from '../../store';
import {figmentApi} from '../../api/client';
import {Colors, Spacing, FontSize, Radius} from '../../theme';
import {AlertTriangleIcon, RefreshCwIcon} from './Icons';

export const OfflineBanner: React.FC = () => {
  const {backendOnline, theme} = useAppStore();
  const [retrying, setRetrying] = useState(false);

  if (backendOnline) return null;

  const handleRetry = async () => {
    setRetrying(true);
    await figmentApi.checkConnection();
    setRetrying(false);
  };

  return (
    <View
      style={[
        styles.banner,
        {
          backgroundColor: theme.dark ? '#451A03' : '#FEF3C7',
          borderColor: theme.dark ? '#78350F' : '#FDE68A',
        },
      ]}>
      <View style={styles.leftRow}>
        <AlertTriangleIcon size={18} color={Colors.warning} />
        <View style={styles.textContainer}>
          <Text
            style={[
              styles.title,
              {color: theme.dark ? '#FCD34D' : '#92400E'},
            ]}>
            FIGMENT Shield Offline
          </Text>
          <Text
            style={[
              styles.subtitle,
              {color: theme.dark ? '#FDE68A' : '#B45309'},
            ]}>
            Risk analysis unavailable. You can still continue to UPI apps.
          </Text>
        </View>
      </View>

      <TouchableOpacity
        onPress={handleRetry}
        disabled={retrying}
        style={[styles.retryBtn, {backgroundColor: theme.dark ? '#78350F' : '#FDE68A'}]}>
        {retrying ? (
          <ActivityIndicator size="small" color={Colors.warning} />
        ) : (
          <RefreshCwIcon size={14} color={Colors.warning} />
        )}
      </TouchableOpacity>
    </View>
  );
};

const styles = StyleSheet.create({
  banner: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.sm + 2,
    marginHorizontal: Spacing.lg,
    marginVertical: Spacing.xs,
    borderRadius: Radius.md,
    borderWidth: 1,
  },
  leftRow: {
    flexDirection: 'row',
    alignItems: 'center',
    flex: 1,
  },
  textContainer: {
    marginLeft: Spacing.sm,
    flex: 1,
  },
  title: {
    fontSize: FontSize.xs,
    fontWeight: '700',
  },
  subtitle: {
    fontSize: FontSize.xxs,
    marginTop: 1,
  },
  retryBtn: {
    width: 28,
    height: 28,
    borderRadius: Radius.sm,
    alignItems: 'center',
    justifyContent: 'center',
    marginLeft: Spacing.sm,
  },
});
