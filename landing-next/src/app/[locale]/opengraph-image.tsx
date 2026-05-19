import { ImageResponse } from "next/og";

export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OgImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "1200px",
          height: "630px",
          display: "flex",
          flexDirection: "column",
          alignItems: "flex-start",
          justifyContent: "center",
          background: "#0a0a0a",
          padding: "72px 80px",
          fontFamily: "sans-serif",
          position: "relative",
          overflow: "hidden",
        }}
      >
        {/* Background grid lines */}
        <div
          style={{
            position: "absolute",
            inset: 0,
            backgroundImage:
              "linear-gradient(rgba(51,255,51,0.04) 1px, transparent 1px), linear-gradient(90deg, rgba(51,255,51,0.04) 1px, transparent 1px)",
            backgroundSize: "60px 60px",
          }}
        />

        {/* Top-right glow */}
        <div
          style={{
            position: "absolute",
            top: "-120px",
            right: "-120px",
            width: "480px",
            height: "480px",
            borderRadius: "50%",
            background:
              "radial-gradient(circle, rgba(51,255,51,0.18) 0%, transparent 70%)",
          }}
        />

        {/* Badge */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "8px",
            marginBottom: "28px",
          }}
        >
          <div
            style={{
              background: "rgba(51,255,51,0.12)",
              border: "1px solid rgba(51,255,51,0.30)",
              borderRadius: "6px",
              padding: "4px 12px",
              fontSize: "14px",
              color: "#33ff33",
              letterSpacing: "0.05em",
            }}
          >
            &gt;_
          </div>
          <span
            style={{
              fontSize: "14px",
              color: "rgba(255,255,255,0.45)",
              letterSpacing: "0.04em",
            }}
          >
            v1.0 · Open Source · EU AI Act Art. 14
          </span>
        </div>

        {/* Main title */}
        <div
          style={{
            fontSize: "56px",
            fontWeight: 700,
            color: "#ffffff",
            lineHeight: 1.12,
            letterSpacing: "-0.02em",
            marginBottom: "20px",
            maxWidth: "820px",
          }}
        >
          OpenCloud Control Plane
        </div>

        {/* Highlight line */}
        <div
          style={{
            fontSize: "32px",
            fontWeight: 600,
            color: "#33ff33",
            marginBottom: "28px",
            lineHeight: 1.25,
          }}
        >
          Governance-first AI agent orchestration
        </div>

        {/* Subtitle */}
        <div
          style={{
            fontSize: "18px",
            color: "rgba(255,255,255,0.55)",
            lineHeight: 1.55,
            maxWidth: "700px",
          }}
        >
          Every autonomous action verified, logged, and reversible.
          Policy-enforced. Tamper-evident. Self-hosted or managed.
        </div>

        {/* Bottom bar */}
        <div
          style={{
            position: "absolute",
            bottom: "48px",
            left: "80px",
            right: "80px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <span
            style={{
              fontSize: "16px",
              fontWeight: 700,
              color: "#33ff33",
              letterSpacing: "0.08em",
            }}
          >
            OCCP
          </span>
          <span
            style={{
              fontSize: "14px",
              color: "rgba(255,255,255,0.30)",
              letterSpacing: "0.02em",
            }}
          >
            occp.ai
          </span>
        </div>
      </div>
    ),
    { ...size },
  );
}
