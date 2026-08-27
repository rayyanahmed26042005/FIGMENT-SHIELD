import React, {useState} from 'react';
import {
  View,
  Text,
  StyleSheet,
  FlatList,
  TouchableOpacity,
  TextInput,
} from 'react-native';
import {useNavigation} from '@react-navigation/native';
import type {NativeStackNavigationProp} from '@react-navigation/native-stack';
import {useAppStore} from '../store';
import {Colors, Spacing, FontSize, Radius, Shadows} from '../theme';
import type {RootStackParamList, TransactionRecord, Decision} from '../types';
import {formatINR, formatTransactionTime, getDecisionBadge} from '../utils/formatters';
import {
  HistoryIcon,
  ChevronRightIcon,
  ShieldCheckIcon,
  AlertTriangleIcon,
  ShieldAlertIcon,
} from '../components/common/Icons';

type NavigationProp = NativeStackNavigationProp<RootStackParamList>;

export const ActivityScreen: React.FC = () => {
  const navigation = useNavigation<NavigationProp>();
  const {theme, transactions} = useAppStore();

  const [filter, setFilter] = useState<'ALL' | Decision>('ALL');
  const [searchQuery, setSearchQuery] = useState('');

  const filteredTransactions = transactions.filter(tx => {
    const matchesFilter = filter === 'ALL' || tx.decision === filter;
    const matchesSearch =
      !searchQuery ||
      (tx.merchant_name && tx.merchant_name.toLowerCase().includes(searchQuery.toLowerCase())) ||
      tx.receiver_vpa.toLowerCase().includes(searchQuery.toLowerCase());
    return matchesFilter && matchesSearch;
  });

  const renderTransactionItem = ({item}: {item: TransactionRecord}) => {
    const badge = getDecisionBadge(item.decision);

    return (
      <TouchableOpacity
        activeOpacity={0.7}
        onPress={() => navigation.navigate('TransactionDetail', {transaction: item})}
        style={[
          styles.txCard,
          {
            backgroundColor: theme.colors.surface,
            borderColor: theme.colors.cardBorder,
          },
        ]}>
        <View style={styles.leftRow}>
          <View
            style={[
              styles.avatarBox,
              {backgroundColor: theme.colors.primarySurface},
            ]}>
            {item.decision === 'ALLOW' ? (
              <ShieldCheckIcon size={20} color={Colors.success} />
            ) : item.decision === 'CHALLENGE' ? (
              <AlertTriangleIcon size={20} color={Colors.warning} />
            ) : (
              <ShieldAlertIcon size={20} color={Colors.danger} />
            )}
          </View>

          <View style={styles.infoCol}>
            <Text style={[styles.merchantText, {color: theme.colors.text}]} numberOfLines={1}>
              {item.merchant_name || item.receiver_vpa}
            </Text>
            <Text style={[styles.metaText, {color: theme.colors.textSecondary}]}>
              {formatTransactionTime(item.timestamp)} • {item.receiver_vpa}
            </Text>
          </View>
        </View>

        <View style={styles.rightCol}>
          <Text style={[styles.amountText, {color: theme.colors.text}]}>
            {formatINR(item.amount)}
          </Text>
          <View
            style={[
              styles.decisionChip,
              {backgroundColor: theme.dark ? badge.darkBgColor : badge.bgColor},
            ]}>
            <Text style={[styles.decisionText, {color: badge.color}]}>
              {badge.label}
            </Text>
          </View>
        </View>
      </TouchableOpacity>
    );
  };

  return (
    <View style={[styles.container, {backgroundColor: theme.colors.background}]}>
      {/* Top Header */}
      <View style={styles.header}>
        <Text style={[styles.title, {color: theme.colors.text}]}>Transaction Activity</Text>
        <Text style={[styles.subtitle, {color: theme.colors.textSecondary}]}>
          {transactions.length} Security Audits Conducted
        </Text>
      </View>

      {/* Search Input */}
      <View style={styles.searchContainer}>
        <TextInput
          style={[
            styles.searchInput,
            {
              backgroundColor: theme.colors.surface,
              borderColor: theme.colors.border,
              color: theme.colors.text,
            },
          ]}
          placeholder="Search by merchant name or UPI ID..."
          placeholderTextColor={theme.colors.textTertiary}
          value={searchQuery}
          onChangeText={setSearchQuery}
        />
      </View>

      {/* Filter Tabs */}
      <View style={styles.filtersRow}>
        {(['ALL', 'ALLOW', 'CHALLENGE', 'BLOCK'] as const).map(tab => {
          const isSelected = filter === tab;
          const label =
            tab === 'ALL'
              ? 'All'
              : tab === 'ALLOW'
              ? 'Safe'
              : tab === 'CHALLENGE'
              ? 'Suspicious'
              : 'Blocked';

          return (
            <TouchableOpacity
              key={tab}
              activeOpacity={0.7}
              onPress={() => setFilter(tab)}
              style={[
                styles.filterChip,
                {
                  backgroundColor: isSelected
                    ? theme.colors.primary
                    : theme.colors.surfaceVariant,
                },
              ]}>
              <Text
                style={[
                  styles.filterText,
                  {color: isSelected ? Colors.white : theme.colors.textSecondary},
                ]}>
                {label}
              </Text>
            </TouchableOpacity>
          );
        })}
      </View>

      {/* Timeline List */}
      <FlatList
        data={filteredTransactions}
        keyExtractor={item => item.transaction_id}
        renderItem={renderTransactionItem}
        contentContainerStyle={styles.listContent}
        showsVerticalScrollIndicator={false}
        ListEmptyComponent={
          <View style={styles.emptyContainer}>
            <HistoryIcon size={48} color={theme.colors.textTertiary} />
            <Text style={[styles.emptyTitle, {color: theme.colors.text}]}>
              No Transactions Found
            </Text>
            <Text style={[styles.emptyDesc, {color: theme.colors.textSecondary}]}>
              Transactions evaluated by FIGMENT Shield will appear in this timeline.
            </Text>
          </View>
        }
      />
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
  },
  header: {
    paddingHorizontal: Spacing.lg,
    paddingTop: Spacing.xl,
    paddingBottom: Spacing.sm,
  },
  title: {
    fontSize: FontSize.xxl,
    fontWeight: '800',
  },
  subtitle: {
    fontSize: FontSize.xs,
    marginTop: 2,
  },
  searchContainer: {
    paddingHorizontal: Spacing.lg,
    marginVertical: Spacing.sm,
  },
  searchInput: {
    height: 46,
    borderRadius: Radius.lg,
    paddingHorizontal: Spacing.md,
    fontSize: FontSize.sm,
    borderWidth: 1,
  },
  filtersRow: {
    flexDirection: 'row',
    paddingHorizontal: Spacing.lg,
    gap: Spacing.sm,
    marginBottom: Spacing.md,
  },
  filterChip: {
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.xs + 2,
    borderRadius: Radius.full,
  },
  filterText: {
    fontSize: FontSize.xs,
    fontWeight: '700',
  },
  listContent: {
    paddingHorizontal: Spacing.lg,
    paddingBottom: Spacing.xxxl,
    gap: Spacing.sm,
  },
  txCard: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: Spacing.md,
    borderRadius: Radius.xl,
    borderWidth: 1,
    ...Shadows.sm,
  },
  leftRow: {
    flexDirection: 'row',
    alignItems: 'center',
    flex: 1,
  },
  avatarBox: {
    width: 44,
    height: 44,
    borderRadius: Radius.md,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: Spacing.md,
  },
  infoCol: {
    flex: 1,
  },
  merchantText: {
    fontSize: FontSize.sm,
    fontWeight: '700',
  },
  metaText: {
    fontSize: FontSize.xxs,
    marginTop: 2,
  },
  rightCol: {
    alignItems: 'flex-end',
    marginLeft: Spacing.sm,
  },
  amountText: {
    fontSize: FontSize.md,
    fontWeight: '800',
  },
  decisionChip: {
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: Radius.xs,
    marginTop: 4,
  },
  decisionText: {
    fontSize: FontSize.xxs,
    fontWeight: '800',
    textTransform: 'uppercase',
  },
  emptyContainer: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: Spacing.huge,
    gap: Spacing.sm,
  },
  emptyTitle: {
    fontSize: FontSize.md,
    fontWeight: '700',
  },
  emptyDesc: {
    fontSize: FontSize.xs,
    textAlign: 'center',
    paddingHorizontal: Spacing.xl,
  },
});
