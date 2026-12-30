const LETTERS =
  'M260 521h40.5v120h129v29H260ZM477.5 521H656v28H477.5ZM477.5 575.5H598v27h-75a5 5 0 0 0-5 5V636a5 5 0 0 0 5 5h131.5v29h-177ZM740 521h146.5a32 32 0 0 1 32 32v85a32 32 0 0 1-32 32H740a32 32 0 0 1-32-32v-85a32 32 0 0 1 32-32Zm13.5 28a5 5 0 0 0-5 5v82a5 5 0 0 0 5 5h119a5 5 0 0 0 5-5v-82a5 5 0 0 0-5-5ZM1201.4 521.8L1264 521.8L1303.2 558.6L1268 585ZM1345.2 595.4L1424.8 670.6L1362 670.6L1314.8 624.6Z';
const SECOND_E =
  'M975.3 523.5L1167.2 523.5L1144.2 549.1L975.3 549.1ZM975.3 577.7L1004.5 577.7L975.3 607.8ZM1022.5 577.7L1110.3 577.7L1088.1 603.9L1013.7 603.9L1013.7 642.1L1166.8 642.1L1142.9 668.8L975.3 668.8L975.3 628.4Z';
const SECOND_E_LINES =
  'M1001.5 549.1L1013.3 537L1097.4 537L1109.8 523.5M1096.1 668.8L1109.6 654.8L1154.5 654.8M1124.5 576.8L1099.3 604.7M1133.9 576.8L1108.7 604.7';
const X_LINES =
  'M1193 533L1252.4 590.6L1182 660M1382 505L1306.8 549.4M1459 526L1361.6 591L1428 656M1274 672L1307.2 638.6L1347 677';
const SWOOSH = 'M1193 670C1300 552 1440 446 1730 449C1520 456 1370 530 1257 670Z';
const SWOOSH_SHADE = 'M1236 670C1330 562 1470 462 1730 449C1520 456 1370 530 1257 670Z';
const AI =
  'M1462 669L1544.4 524.6L1589 524.6L1668.8 669L1629.8 669L1613.8 640.6L1538 640.6L1552.6 614.8L1599 614.8L1566.4 557.4L1502.2 669ZM1699.8 524.8L1738.4 524.8L1738.4 669L1699.8 669Z';
const AI_CIRCUIT =
  'M1550.4 538L1540 557.4L1544 574L1521 615.4L1504.4 615.4L1484.4 653.4M1568 540L1581.6 540L1598 571L1608 571M1562 627.6L1626 627.6L1647 658M1729 543L1729 563L1712.4 579.4L1712.4 617M1726.8 595L1726.8 627L1716 638L1716 654';
const CIRCUIT =
  'M1440 562.6L1468 562.6L1482 575.6L1510 575.6M1408 593L1500 593M1430.4 627L1456.8 627L1473.2 610.6L1491 610.6M1649 520L1649 556L1640 565.6L1614 565.6M1697.4 551.2L1669.6 551.2L1646.4 577L1620 577M1678 593L1629 593M1640 610.4L1655.4 610.4L1671.6 628.8L1697.4 628.8';
const AI_NODES = [
  [1550.4, 538],
  [1484.4, 653.4],
  [1568, 540],
  [1562, 627.6],
  [1647, 658],
  [1729, 543],
  [1726.8, 595],
  [1716, 654],
] as const;
const CIRCUIT_NODES = [
  [1437, 562.6],
  [1405.6, 593],
  [1428, 627],
  [1649, 517.4],
  [1680.6, 593],
] as const;

function Nodes({ at, radius }: { at: typeof AI_NODES | typeof CIRCUIT_NODES; radius: number }) {
  return at.map(([x, y]) => <circle key={`${x} ${y}`} cx={x} cy={y} r={radius} />);
}

interface Props {
  className?: string;
  /** For small sizes, where the circuit lines would blur into the letters. */
  compact?: boolean;
}

export function Logo({ className = '', compact = false }: Props) {
  return (
    <svg
      role="img"
      aria-label="LeoExAI"
      viewBox="260 416 1539 308"
      className={`block ${className}`}
    >
      <defs>
        <linearGradient id="logo-swoosh" x1="0" y1="1" x2="1" y2="0">
          <stop offset="0" stopColor="var(--logo-gold-deep)" />
          <stop offset="0.6" stopColor="var(--logo-gold-light)" />
        </linearGradient>
      </defs>
      <path fill="var(--logo-ink)" fillRule="evenodd" d={LETTERS} />
      <g stroke="var(--logo-line)" strokeWidth={compact ? 7 : 5}>
        <path fill="var(--logo-ink)" d={SECOND_E} />
        <path fill="none" strokeWidth={compact ? 5.6 : 4} d={SECOND_E_LINES} />
        <path fill="none" strokeWidth={compact ? 4 : 2.6} opacity={0.8} d={X_LINES} />
      </g>
      <path fill="url(#logo-swoosh)" d={SWOOSH} />
      <path fill="var(--logo-gold-deep)" d={SWOOSH_SHADE} />
      {compact ? (
        <path fill="var(--logo-ai-solid)" stroke="var(--logo-ai-solid)" strokeWidth={4} d={AI} />
      ) : (
        <>
          <g fill="none" stroke="var(--logo-line)" strokeWidth={2.6}>
            <path d={CIRCUIT} />
            <Nodes at={CIRCUIT_NODES} radius={4} />
          </g>
          <path fill="var(--logo-ai)" stroke="var(--logo-ai-edge)" strokeWidth={6} d={AI} />
          <path fill="none" stroke="var(--logo-circuit)" strokeWidth={3} d={AI_CIRCUIT} />
          <g fill="var(--logo-circuit)">
            <Nodes at={AI_NODES} radius={4.2} />
          </g>
        </>
      )}
    </svg>
  );
}
