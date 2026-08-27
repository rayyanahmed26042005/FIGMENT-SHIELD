import React, {useEffect} from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  FlatList,
  RefreshControl,
} from 'react-native';
import {useNavigation} from '@react-navigation/native';
import type {NativeStackNavigationProp} from '@react-navigation/native-stack';
import {useAppStore} from '../store';
import {Colors, Spacing, FontSize, Radius, Shadows} from '../theme';
import type {RootStackParamList, TransactionRecord} from '../types';
import {Header} from '../components/common/Header';
import {OfflineBanner} from '../components/common/OfflineBanner';
import {
  QrCodeIcon,
  PhoneIcon,
  LinkIcon,
  FlaskIcon,
  ChevronRightIcon,
  ShieldCheckIcon,
} from '../components/common/Icons';
import {formatINR, formatTransactionTime, getDecisionBadge} from '../utils/formatters';
import {figmentApi} from '../api/client';

type NavigationProp = NativeStackNavigationProp<RootStackParamList>;

export const HomeScreen: React.FC = () => {
  const navigation = useNavigation<NavigationProp>();
  const {theme, transactions, trustedReceivers, backendOnline} = useAppStore();
  const [refreshing, setRefreshing] = React.useState(false);

  useEffect(() => {
    // Initial health check
    figmentApi.checkConnection();
  }, []);

  const onRefresh = async () => {
    setRefreshing(true);
    await figmentApi.checkConnection();
    setRefreshing(false);
  };

  const sampleReceivers = [
    {name: 'Swiggy', vpa: 'swiggy@icici', avatarBg: '#FC8019'},
    {name: 'Zomato', vpa: 'zomato@hdfcbank', avatarBg: '#CB202D'},
    {name: 'Amazon Pay', vpa: 'amazon@apl', avatarBg: '#FF9900'},
    {name: 'Uber India', vpa: 'uber@axisbank', avatarBg: '#000000'},
    {name: 'Electricity Board', vpa: 'tsnpdcl@sbi', avatarBg: '#0284C7'},
  ];

  return (
    <View style={[styles.container, {backgroundColor: theme.colors.background}]}>
      <Header onDevPress={() => navigation.navigate('Developer')} />
      <OfflineBanner />

      <ScrollView
        showsVerticalScrollIndicator={false}
        contentContainerStyle={styles.scrollContent}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={onRefresh}
            colors={[Colors.primary]}
          />
        }>
        {/* Security Status Card */}
        <View
          style={[
            styles.shieldStatusCard,
            {
              backgroundColor: backendOnline
                ? theme.colors.primarySurface
                : theme.colors.surfaceVariant,
              borderColor: backendOnline ? Colors.primaryLight + '50' : theme.colors.border,
            },
          ]}>
          <View style={styles.shieldLeft}>
            <View
              style={[
                styles.shieldIconBox,
                {backgroundColor: backendOnline ? Colors.primary : Colors.warning},
              ]}>
              <ShieldCheckIcon size={24} color={Colors.white} />
            </View>
            <View style={styles.shieldTextContainer}>
              <Text style={[styles.shieldTitle, {color: theme.colors.text}]}>
                FIGMENT Real-Time Protection
              </Text>
              <Text style={[styles.shieldDesc, {color: theme.colors.textSecondary}]}>
                {backendOnline
                  ? 'All UPI requests screened by 4 AI Agents'
                  : 'Operating in Offline Protection Mode'}
              </Text>
            </View>
          </View>
        </View>

        {/* Quick Actions Grid */}
        <Text style={[styles.sectionTitle, {color: theme.colors.textSecondary}]}>
          QUICK ACTIONS
        </Text>
        <View style={styles.quickActionsGrid}>
          {/* Scan QR */}
          <TouchableOpacity
            activeOpacity={0.8}
            onPress={() => navigation.navigate('MainTabs', {screen: 'Scan'})}
            style={[
              styles.actionCard,
              {
                backgroundColor: theme.colors.surface,
                borderColor: theme.colors.cardBorder,
              },
            ]}>
            <View style={[styles.actionIconBox, {backgroundColor: Colors.primary + '15'}]}>
              <QrCodeIcon size={26} color={Colors.primary} />
            </View>
            <Text style={[styles.actionLabel, {color: theme.colors.text}]}>
              Scan UPI QR
            </Text>
            <Text style={[styles.actionSub, {color: theme.colors.textSecondary}]}>
              Camera / BHIM
            </Text>
          </TouchableOpacity>

          {/* Pay UPI ID / Mobile */}
          <TouchableOpacity
            activeOpacity={0.8}
            onPress={() => navigation.navigate('PayManual')}
            style={[
              styles.actionCard,
              {
                backgroundColor: theme.colors.surface,
                borderColor: theme.colors.cardBorder,
              },
            ]}>
            <View style={[styles.actionIconBox, {backgroundColor: Colors.agentPattern + '15'}]}>
              <PhoneIcon size={26} color={Colors.agentPattern} />
            </View>
            <Text style={[styles.actionLabel, {color: theme.colors.text}]}>
              Pay UPI / Phone
            </Text>
            <Text style={[styles.actionSub, {color: theme.colors.textSecondary}]}>
              Behavior Telemetry
            </Text>
          </TouchableOpacity>

          {/* Paste Payment Link */}
          <TouchableOpacity
            activeOpacity={0.8}
            onPress={() => navigation.navigate('PaymentLink')}
            style={[
              styles.actionCard,
              {
                backgroundColor: theme.colors.surface,
                borderColor: theme.colors.cardBorder,
              },
            ]}>
            <View style={[styles.actionIconBox, {backgroundColor: Colors.agentNetwork + '15'}]}>
              <LinkIcon size={26} color={Colors.agentNetwork} />
            </View>
            <Text style={[styles.actionLabel, {color: theme.colors.text}]}>
              Payment Link
            </Text>
            <Text style={[styles.actionSub, {color: theme.colors.textSecondary}]}>
              Razorpay / URL
            </Text>
          </TouchableOpacity>

          {/* Developer Hackathon Scenarios */}
          <TouchableOpacity
            activeOpacity={0.8}
            onPress={() => navigation.navigate('Developer')}
            style={[
              styles.actionCard,
              {
                backgroundColor: theme.colors.surface,
                borderColor: theme.colors.cardBorder,
              },
            ]}>
            <View style={[styles.actionIconBox, {backgroundColor: Colors.agentBiometric + '15'}]}>
              <FlaskIcon size={26} color={Colors.agentBiometric} />
            </View>
            <Text style={[styles.actionLabel, {color: theme.colors.text}]}>
              Demo Presets
            </Text>
            <Text style={[styles.actionSub, {color: theme.colors.textSecondary}]}>
              Live Scam Scenarios
            </Text>
          </TouchableOpacity>
        </View>

        {/* Recent Receivers (Horizontal) */}
        <View style={styles.sectionHeaderRow}>
          <Text style={[styles.sectionTitle, {color: theme.colors.textSecondary}]}>
            FREQUENT RECEIVERS
          </Text>
        </View>
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.receiversScroll}>
          {sampleReceivers.map((rec, index) => (
            <TouchableOpacity
              key={`rec-${index}`}
              activeOpacity={0.7}
              onPress={() =>
                navigation.navigate('PayManual', {
                  prefillVpa: rec.vpa,
                  prefillName: rec.name,
                })
              }
              style={styles.receiverItem}>
              <View style={[styles.receiverAvatar, {backgroundColor: rec.avatarBg}]}>
                <Text style={styles.receiverInitial}>{rec.name.charAt(0)}</Text>
              </View>
              <Text
                style={[styles.receiverName, {color: theme.colors.text}]}
                numberOfLines={1}>
                {rec.name}
              </Text>
              <Text
                style={[styles.receiverVpa, {color: theme.colors.textSecondary}]}
                numberOfLines={1}>
                {rec.vpa.split('@')[0]}
              </Text>
            </TouchableOpacity>
          ))}
        </ScrollView>

        {/* Recent Transactions List */}
        <View style={styles.sectionHeaderRow}>
          <Text style={[styles.sectionTitle, {color: theme.colors.textSecondary}]}>
            RECENT ACTIVITY
          </Text>
          <TouchableOpacity
            onPress={() => navigation.navigate('MainTabs', {screen: 'Activity'})}>
            <Text style={[styles.viewAllText, {color: theme.colors.primary}]}>
              View All
            </Text>
          </TouchableOpacity>
        </View>

        <View style={styles.transactionsContainer}>
          {transactions.slice(0, 4).map((tx, idx) => {
            const badge = getDecisionBadge(tx.decision);
            return (
              <TouchableOpacity
                key={`home-tx-${idx}`}
                activeOpacity={0.7}
                onPress={() => navigation.navigate('TransactionDetail', {transaction: tx})}
                style={[
                  styles.txCard,
                  {
                    backgroundColor: theme.colors.surface,
                    borderColor: theme.colors.cardBorder,
                  },
                ]}>
                <View style={styles.txLeft}>
                  <View
                    style={[
                      styles.txInitialBox,
                      {backgroundColor: theme.colors.primarySurface},
                    ]}>
                    <Text style={[styles.txInitialText, {color: theme.colors.primary}]}>
                      {(tx.merchant_name || tx.receiver_vpa).charAt(0).toUpperCase()}
                    </Text>
                  </View>
                  <View style={styles.txDetails}>
                    <Text
                      style={[styles.txMerchant, {color: theme.colors.text}]}
                      numberOfLines={1}>
                      {tx.merchant_name || tx.receiver_vpa}
                    </Text>
                    <Text style={[styles.txTime, {color: theme.colors.textSecondary}]}>
                      {formatTransactionTime(tx.timestamp)} • {tx.receiver_vpa}
                    </Text>
                  </View>
                </View>

                <View style={styles.txRight}>
                  <Text style={[styles.txAmount, {color: theme.colors.text}]}>
                    {formatINR(tx.amount)}
                  </Text>
                  <View
                    style={[
                      styles.txDecisionChip,
                      {backgroundColor: theme.dark ? badge.darkBgColor : badge.bgColor},
                    ]}>
                    <Text style={[styles.txDecisionText, {color: badge.color}]}>
                      {badge.label}
                    </Text>
                  </View>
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
  scrollContent: {
    paddingBottom: Spacing.xxxl,
  },
  shieldStatusCard: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginHorizontal: Spacing.lg,
    marginTop: Spacing.xs,
    marginBottom: Spacing.lg,
    padding: Spacing.md,
    borderRadius: Radius.lg,
    borderWidth: 1,
  },
  shieldLeft: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  shieldIconBox: {
    width: 44,
    height: 44,
    borderRadius: Radius.full,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: Spacing.md,
  },
  shieldTextContainer: {
    flex: 1,
  },
  shieldTitle: {
    fontSize: FontSize.sm,
    fontWeight: '700',
  },
  shieldDesc: {
    fontSize: FontSize.xs,
    marginTop: 2,
  },
  sectionTitle: {
    fontSize: FontSize.xxs,
    fontWeight: '700',
    letterSpacing: 1,
    paddingHorizontal: Spacing.lg,
    marginBottom: Spacing.sm,
  },
  sectionHeaderRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: Spacing.lg,
    marginTop: Spacing.lg,
    marginBottom: Spacing.sm,
  },
  viewAllText: {
    fontSize: FontSize.xs,
    fontWeight: '700',
  },
  quickActionsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    paddingHorizontal: Spacing.lg,
    gap: Spacing.md,
  },
  actionCard: {
    width: '47.5%',
    padding: Spacing.md,
    borderRadius: Radius.xl,
    borderWidth: 1,
    alignItems: 'center',
    ...Shadows.sm,
  },
  actionIconBox: {
    width: 52,
    height: 52,
    borderRadius: Radius.full,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: Spacing.sm,
  },
  actionLabel: {
    fontSize: FontSize.sm,
    fontWeight: '700',
    textAlign: 'center',
  },
  actionSub: {
    fontSize: FontSize.xxs,
    marginTop: 2,
    textAlign: 'center',
  },
  receiversScroll: {
    paddingHorizontal: Spacing.lg,
    gap: Spacing.md,
  },
  receiverItem: {
    alignItems: 'center',
    width: 72,
  },
  receiverAvatar: {
    width: 54,
    height: 54,
    borderRadius: Radius.full,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: Spacing.xs,
    elevation: 2,
  },
  receiverInitial: {
    color: Colors.white,
    fontSize: FontSize.lg,
    fontWeight: '700',
  },
  receiverName: {
    fontSize: FontSize.xs,
    fontWeight: '600',
    textAlign: 'center',
    width: '100%',
  },
  receiverVpa: {
    fontSize: FontSize.xxs,
    textAlign: 'center',
    width: '100%',
  },
  transactionsContainer: {
    paddingHorizontal: Spacing.lg,
    gap: Spacing.sm,
  },
  txCard: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: Spacing.md,
    borderRadius: Radius.lg,
    borderWidth: 1,
  },
  txLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    flex: 1,
  },
  txInitialBox: {
    width: 40,
    height: 40,
    borderRadius: Radius.md,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: Spacing.md,
  },
  txInitialText: {
    fontSize: FontSize.md,
    fontWeight: '700',
  },
  txDetails: {
    flex: 1,
  },
  txMerchant: {
    fontSize: FontSize.sm,
    fontWeight: '700',
  },
  txTime: {
    fontSize: FontSize.xxs,
    marginTop: 2,
  },
  txRight: {
    alignItems: 'flex-end',
    marginLeft: Spacing.sm,
  },
  txAmount: {
    fontSize: FontSize.md,
    fontWeight: '700',
  },
  txDecisionChip: {
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: Radius.xs,
    marginTop: 4,
  },
  txDecisionText: {
    fontSize: FontSize.xxs,
    fontWeight: '700',
    textTransform: 'uppercase',
  },
});
