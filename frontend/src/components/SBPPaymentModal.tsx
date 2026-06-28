import { useEffect, useRef, useState } from 'react';
import { confirmSBPPayment, getSBPStatus, initSBPPayment } from '../api/payments';

const AUTO_CONFIRM_SECS = 5;

interface Props {
  orderId?: number | null;
  amount: number;
  currency?: string;
  onClose: () => void;
  onSuccess: () => void;
}

type Phase = 'init' | 'qr' | 'polling' | 'success' | 'error';

export default function SBPPaymentModal({ orderId, amount, currency = 'RUB', onClose, onSuccess }: Props) {
  const [phase, setPhase] = useState<Phase>('init');
  const [attemptId, setAttemptId] = useState<string>('');
  const [qrUrl, setQrUrl] = useState<string>('');
  const [error, setError] = useState<string>('');
  const [countdown, setCountdown] = useState<number | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const maxPollRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const countdownRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const autoConfirmedRef = useRef(false);

  const clearTimers = () => {
    if (pollRef.current) clearInterval(pollRef.current);
    if (maxPollRef.current) clearTimeout(maxPollRef.current);
    if (countdownRef.current) clearInterval(countdownRef.current);
  };

  useEffect(() => {
    startPayment();
    return clearTimers;
  }, []);

  // Запускаем обратный отсчет, когда активна QR-фаза и готов attemptId.
  useEffect(() => {
    if (phase !== 'qr' || !attemptId) return;
    autoConfirmedRef.current = false;
    setCountdown(AUTO_CONFIRM_SECS);
    countdownRef.current = setInterval(() => {
      setCountdown(prev => {
        if (prev === null || prev <= 1) {
          clearInterval(countdownRef.current!);
          countdownRef.current = null;
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => {
      if (countdownRef.current) clearInterval(countdownRef.current);
    };
  }, [phase, attemptId]);

  // Автоматически подтверждаем оплату, когда отсчет дошел до 0.
  useEffect(() => {
    if (countdown === 0 && phase === 'qr' && attemptId && !autoConfirmedRef.current) {
      autoConfirmedRef.current = true;
      setCountdown(null);
      handleSimulatePay();
    }
  }, [countdown]);

  const startPayment = async () => {
    setPhase('init');
    try {
      const res = await initSBPPayment({
        order_id: orderId ?? null,
        amount,
        currency,
        description: `Оплата заказа TradeIQ${orderId ? ` #${orderId}` : ''}`,
      });
      setAttemptId(res.attempt_id);
      setQrUrl(res.qr_url);
      setPhase('qr');
    } catch {
      setError('Не удалось инициировать платёж. Попробуйте снова.');
      setPhase('error');
    }
  };

  const startPolling = (id: string) => {
    setPhase('polling');
    let ticks = 0;
    pollRef.current = setInterval(async () => {
      ticks++;
      try {
        const status = await getSBPStatus(id);
        if (status.status === 'COMPLETED') {
          clearTimers();
          setPhase('success');
          setTimeout(onSuccess, 1200);
        } else if (status.status === 'FAILED') {
          clearTimers();
          setError('Платёж отклонён банком.');
          setPhase('error');
        }
      } catch {
        // Игнорируем временные ошибки polling.
      }
      if (ticks >= 30) {
        clearTimers();
        setError('Время ожидания оплаты истекло. Попробуйте снова.');
        setPhase('error');
      }
    }, 2000);
  };

  const handleSimulatePay = async () => {
    clearTimers();
    setPhase('polling');
    try {
      const res = await confirmSBPPayment(attemptId);
      if (res.status === 'COMPLETED') {
        setPhase('success');
        setTimeout(onSuccess, 1200);
      } else {
        startPolling(attemptId);
      }
    } catch {
      startPolling(attemptId);
    }
  };

  const formatAmount = (a: number, cur: string) =>
    new Intl.NumberFormat('ru-RU', { style: 'currency', currency: cur }).format(a);

  return (
    <div style={styles.overlay} role="dialog" aria-modal aria-label="Оплата через СБП">
      <div style={styles.modal}>
        <div style={styles.header}>
          <span style={styles.headerTitle}>🏦 Оплата через СБП</span>
          <button onClick={onClose} style={styles.closeBtn} aria-label="Закрыть">✕</button>
        </div>

        {/* Test banner */}
        <div style={styles.testBanner}>
          ⚠️ Тестовый режим — реальные средства не списываются
        </div>

        <div style={styles.body}>
          {phase === 'init' && (
            <div style={styles.centered}>
              <div style={styles.spinner}>⏳</div>
              <p style={styles.hint}>Создаём платёж…</p>
            </div>
          )}

          {phase === 'qr' && (
            <>
              <p style={styles.amountLine}>
                К оплате: <strong>{formatAmount(amount, currency)}</strong>
              </p>
              <div style={styles.qrBox}>
                <div style={styles.qrPlaceholder}>
                  <span style={{ fontSize: 64 }}>📱</span>
                  <p style={{ margin: '8px 0 0', fontSize: 12, color: '#64748b' }}>QR-код СБП</p>
                  <p style={{ margin: 4, fontSize: 10, color: '#94a3b8', wordBreak: 'break-all', maxWidth: 200 }}>
                    {qrUrl}
                  </p>
                </div>
              </div>
              {countdown !== null && countdown > 0 ? (
                <p style={styles.countdownHint} data-testid="sbp-countdown">
                  Симуляция сканирования через {countdown} сек…
                </p>
              ) : (
                <p style={styles.hint}>Отсканируйте QR-код в приложении банка или нажмите кнопку ниже</p>
              )}
              <button style={styles.simulateBtn} onClick={handleSimulatePay} data-testid="sbp-confirm-btn">
                ✅ Подтвердить оплату (тест)
              </button>
            </>
          )}

          {phase === 'polling' && (
            <div style={styles.centered}>
              <div style={styles.spinner}>⏳</div>
              <p style={styles.hint}>Ожидаем подтверждение от банка…</p>
            </div>
          )}

          {phase === 'success' && (
            <div style={styles.centered}>
              <div style={{ fontSize: 56 }}>✅</div>
              <p style={{ ...styles.hint, color: '#16a34a', fontWeight: 700 }}>Оплата прошла успешно!</p>
              <p style={{ ...styles.hint, fontSize: 12 }}>Тестовый режим — реальные средства не списаны</p>
            </div>
          )}

          {phase === 'error' && (
            <div style={styles.centered}>
              <div style={{ fontSize: 56 }}>❌</div>
              <p style={{ ...styles.hint, color: '#dc2626' }}>{error}</p>
              <button style={styles.simulateBtn} onClick={startPayment}>
                🔄 Попробовать снова
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  overlay: {
    position: 'fixed',
    inset: 0,
    background: 'rgba(0,0,0,0.5)',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    zIndex: 2000,
  },
  modal: {
    background: '#fff',
    borderRadius: 16,
    width: 360,
    maxWidth: '90vw',
    boxShadow: '0 20px 60px rgba(0,0,0,0.25)',
    overflow: 'hidden',
  },
  header: {
    background: '#1e293b',
    padding: '14px 18px',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  headerTitle: {
    color: '#fff',
    fontWeight: 700,
    fontSize: 15,
  },
  closeBtn: {
    background: 'transparent',
    border: 'none',
    color: '#94a3b8',
    fontSize: 18,
    cursor: 'pointer',
  },
  testBanner: {
    background: '#fef9c3',
    color: '#854d0e',
    padding: '8px 16px',
    fontSize: 12,
    textAlign: 'center',
    borderBottom: '1px solid #fde68a',
  },
  body: {
    padding: '20px 20px 24px',
    minHeight: 220,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    gap: 12,
  },
  amountLine: {
    fontSize: 16,
    color: '#1e293b',
    margin: 0,
  },
  qrBox: {
    border: '2px dashed #e2e8f0',
    borderRadius: 12,
    padding: 16,
    display: 'flex',
    justifyContent: 'center',
  },
  qrPlaceholder: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    textAlign: 'center',
  },
  hint: {
    fontSize: 13,
    color: '#64748b',
    textAlign: 'center',
    margin: 0,
  },
  centered: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    gap: 12,
    padding: '20px 0',
  },
  spinner: {
    fontSize: 40,
    animation: 'spin 1.5s linear infinite',
  },
  countdownHint: {
    fontSize: 13,
    color: '#2563eb',
    textAlign: 'center' as const,
    margin: 0,
    fontWeight: 600,
  },
  simulateBtn: {
    background: '#16a34a',
    color: '#fff',
    border: 'none',
    borderRadius: 8,
    padding: '10px 20px',
    fontSize: 14,
    cursor: 'pointer',
    fontWeight: 600,
    marginTop: 8,
  },
};
