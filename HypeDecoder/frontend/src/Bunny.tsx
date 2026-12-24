import { t } from "./i18n";
import { useId, useState, useEffect } from "react";
import { createPortal } from "react-dom";
import "./bunny.css";

export function Bow() {
  const id = useId();
  return (
    <svg className="bow" viewBox="0 0 140 74" aria-hidden="true">
      <defs>
        <linearGradient id={id} x1="0" x2=".25" y1="0" y2="1">
          {[
            "#b64766",
            "#ef9da7",
            "#ffe7e1",
            "#e18898",
            "#b54e69",
            "#ffc6c8",
          ].map((c, i) => (
            <stop key={c} offset={i / 5} stopColor={c} />
          ))}
        </linearGradient>
      </defs>
      {[-1, 1].map((dir) => (
        <g
          key={dir}
          transform={"translate(70 28) scale(" + dir + " 1)"}
          fill={"url(#" + id + ")"}
          stroke="#ac5163"
          strokeWidth=".55"
        >
          <path d="M0 0 Q23 7 50 43 L32 36 24 42 Q14 14 0 0" />
          <path d="M0 0 Q48 -42 55 -16 C68 30 31 10 0 5Z" />
          <path d="M6 4 Q41 -2 55 4 Q48 16 6 4" fill="#9e3758" opacity=".52" />
          <path d="M8 1 Q36 -14 43 -12" fill="none" stroke="#fff7ec" />
        </g>
      ))}
      <rect
        x="61"
        y="18"
        width="18"
        height="22"
        rx="6"
        fill={"url(#" + id + ")"}
      />
    </svg>
  );
}

export function Bunny({ hug = false }: { hug?: boolean }) {
  const id = useId();
  const fur = "url(#" + id + ")";
  return (
    <svg
      viewBox="0 0 210 201"
      className={"bunny" + (hug ? " hug" : "")}
      aria-hidden="true"
    >
      <defs>
        <radialGradient id={id} cx=".42" cy=".33" r=".7">
          <stop stopColor="#fffdfa" />
          <stop offset=".68" stopColor="#fff5eb" />
          <stop offset="1" stopColor="#e7beaf" />
        </radialGradient>
        <radialGradient id={id + "pink"} cx=".4" cy=".25" r=".8">
          <stop stopColor="#ffd0d5" />
          <stop offset=".64" stopColor="#ee8ea6" />
          <stop offset="1" stopColor="#bb4c70" />
        </radialGradient>
      </defs>
      <ellipse cx="105" cy="183" rx="86" ry="12" fill="#b6757729" />
      <ellipse cx="105" cy="133" rx="57" ry="55" fill={fur} />
      <g className="bunny-head">
        {[-1, 1].map((dir) => (
          <g key={dir} transform={"translate(105 0) scale(" + dir + " 1)"}>
            <g className="ear">
              <path d="M35 32 C82 4 112 119 80 126 Q50 130 48 69Z" fill={fur} />
              <path
                d="M58 47 C74 45 100 114 79 114 Q66 111 58 47"
                fill="#edb8bc"
                opacity=".56"
              />
            </g>
          </g>
        ))}
        <ellipse cx="105" cy="74" rx="66" ry="56" fill={fur} />
        {[-1, 1].map((dir) => (
          <g key={dir} transform={"translate(105 0) scale(" + dir + " 1)"}>
            <ellipse
              cx="39"
              cy="88"
              rx="12"
              ry="6"
              fill="#f7a4b4"
              opacity=".52"
            />
            <g className="eyes">
              <ellipse cx="27" cy="74" rx="5.6" ry="7" fill="#482833" />
              <circle cx="25" cy="71" r="2" fill="white" />
            </g>
            <path
              d="M0 86 q4 10 10 3"
              fill="none"
              stroke="#965a60"
              strokeWidth="1.6"
              strokeLinecap="round"
            />
          </g>
        ))}
        <path d="M98 82 Q105 78 112 82 Q105 93 98 82" fill="#d27e89" />
        <g transform="translate(124 -3) rotate(20 35 25)">
          <svg width="77" height="48">
            <Bow />
          </svg>
        </g>
      </g>
      <g className="cuddle">
        <path
          d="M105 177 C23 131 86 92 105 124 C124 92 187 131 105 177"
          fill={"url(#" + id + "pink)"}
        />
        <path
          d="M78 127 q4 -8 12 -6"
          stroke="#ffede7"
          strokeWidth="4"
          strokeLinecap="round"
          fill="none"
        />
      </g>
      {[-1, 1].map((dir) => (
        <g key={dir} transform={"translate(105 0) scale(" + dir + " 1)"}>
          <g className="paw">
            <ellipse
              cx="37"
              cy="136"
              rx="23"
              ry="15"
              transform="rotate(-36 37 136)"
              fill={fur}
            />
          </g>
          <ellipse cx="46" cy="171" rx="23" ry="26" fill={fur} />
          <ellipse cx="46" cy="176" rx="10" ry="8" fill="#efa8b6" />
          {[39, 46, 53].map((x) => (
            <circle
              key={x}
              cx={x}
              cy={x === 46 ? 160 : 163}
              r="3"
              fill="#efa8b6"
            />
          ))}
        </g>
      ))}
    </svg>
  );
}

export function celebrate() {
  window.dispatchEvent(new Event("wishlist-saved"));
}

export function SavedBunny() {
  const [key, show] = useState(0);
  useEffect(() => {
    let timer: number;
    function saved() {
      show((k) => k + 1);
      clearTimeout(timer);
      timer = window.setTimeout(() => show(0), 2450);
    }
    window.addEventListener("wishlist-saved", saved);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("wishlist-saved", saved);
    };
  }, []);
  return key
    ? createPortal(
        <div className="bunny-toast" role="status" key={key}>
          <Bunny hug />
          {t("Saved to wishlist ♡")}{" "}
        </div>,
        document.querySelector("dialog[open]") ?? document.body,
      )
    : null;
}

export function HugButton() {
  const [hug, play] = useState(0);
  useEffect(() => {
    if (!hug) return;
    const timer = window.setTimeout(() => play(0), 2100);
    return () => clearTimeout(timer);
  }, [hug]);
  return (
    <button
      type="button"
      className="hug-button"
      title={t("Give bunny a hug")}
      aria-label={t("Give bunny a hug")}
      onClick={() => play((n) => n + 1)}
    >
      <Bunny key={hug} hug={!!hug} />
      {hug > 0 && (
        <span key={"hearts" + hug} aria-hidden="true">
          ♡ ♥ ♡
        </span>
      )}
    </button>
  );
}
