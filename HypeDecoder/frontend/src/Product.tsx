import { t } from "./i18n";
import { useId } from "react";

export type Shape = "serum" | "cream" | "toner";

export function Product({ shape, color }: { shape: Shape; color: string }) {
  const id = useId();
  const jar = shape === "cream";
  const dropper = shape === "serum";
  const top = jar ? 101 : dropper ? 68 : 43;
  const x = jar ? 2 : 22;
  const width = 100 - 2 * x;
  return (
    <svg viewBox="0 0 100 160" aria-hidden="true" className="product">
      <defs>
        <linearGradient id={id}>
          <stop stopColor="#361e34" stopOpacity=".32" />
          <stop offset=".14" stopColor="white" stopOpacity=".25" />
          <stop offset=".26" stopColor="white" stopOpacity=".65" />
          <stop offset=".52" stopColor="white" stopOpacity=".1" />
          <stop offset=".89" stopColor="#381933" stopOpacity=".24" />
          <stop offset="1" stopColor="white" stopOpacity=".4" />
        </linearGradient>
      </defs>
      {dropper && (
        <rect x="40" y="6" width="20" height="46" rx="10" fill="#fff6ef" />
      )}
      {["#f9ebe4", "url(#" + id + ")"].map((fill) => (
        <rect
          key={fill}
          fill={fill}
          x={x + 3}
          y={jar ? 84 : dropper ? 41 : 10}
          width={width - 6}
          height={jar ? 20 : dropper ? 31 : 36}
          rx="4"
        />
      ))}
      {[color, "url(#" + id + ")"].map((fill) => (
        <rect
          key={fill}
          fill={fill}
          x={x}
          y={top}
          width={width}
          height={154 - top}
          rx={jar ? 10 : 13}
        />
      ))}
      <g textAnchor="middle" fill="#4b3046">
        <text x="50" y={jar ? 128 : 102} fontFamily="Georgia" fontSize="13">
          h.d.
        </text>
        <text x="50" y={jar ? 137 : 114} fontSize="4" letterSpacing="1.5">
          {t(shape).toUpperCase()}
        </text>
      </g>
    </svg>
  );
}
