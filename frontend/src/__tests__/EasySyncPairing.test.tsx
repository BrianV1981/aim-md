import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { encodeQrMatrix, QrCodeSvg } from "../components/QrCodeSvg";
import { SyncModal } from "../components/SyncModal";
import { MatrixScrambleProvider } from "../theme/scramble";

describe("Issue #16 Regression Suite: 1-Click Device Pairing (aimpair1 + QR), OS Keyring Badges & Auto-Sync UX", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("encodes a valid ISO/IEC 18004 QR matrix with 3 corner 7x7 finder patterns for aimpair1 invites", () => {
    const sampleInvite =
      "aimpair1:eyJ2IjoxLCJlbmRwb2ludCI6Imh0dHA6Ly8xMDAuNjQuMC4xMDoxODc2NSIsInZhdWx0X2lkIjoibm90ZXMiLCJ2YXVsdF9uYW1lIjoiUGVyc29uYWwgTm90ZXMiLCJ0b2tlbiI6InRva2VuXzAxMjM0NTY3ODlhYmNkZWYwMTIzNDU2Nzg5YWJjZGVmIiwiZTJlZSI6dHJ1ZX0";
    const matrix = encodeQrMatrix(sampleInvite);
    expect(matrix).not.toBeNull();
    const n = matrix!.length;
    expect(n).toBeGreaterThanOrEqual(45);

    // Top-left, top-right, and bottom-left 7x7 finder outer ring & 3x3 center must be dark
    for (const [r0, c0] of [
      [0, 0],
      [0, n - 7],
      [n - 7, 0],
    ]) {
      expect(matrix![r0][c0]).toBe(true);
      expect(matrix![r0 + 6][c0 + 6]).toBe(true);
      expect(matrix![r0 + 3][c0 + 3]).toBe(true);
      expect(matrix![r0 + 1][c0 + 1]).toBe(false);
    }

    render(<QrCodeSvg value={sampleInvite} />);
    expect(screen.getByTestId("pairing-qr-svg")).toBeInTheDocument();
  });

  it("generates an aimpair1 invite + QR code and pairs & syncs in 1 click while keeping Power-User controls accessible", async () => {
    const sampleCode = "aimpair1:eyJ2IjoxfQ";
    let pairedOnce = false;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = (init?.method || "GET").toUpperCase();

      if (url.includes("/sync/status")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            device_id: "desktop-pc",
            last_sync_iso: pairedOnce ? "2026-12-30T09:45:00Z" : null,
            last_result: null,
            tracked_files: 3,
            target_config: {
              transport: "peer",
              endpoint: pairedOnce ? "http://100.64.0.10:18765" : "",
              peer_vault_id: pairedOnce ? "notes" : "",
              bucket: "",
              prefix: "aim-md",
              region: "auto",
              git_remote: "origin",
              git_branch: "main",
              encrypt_aimenc1: true,
              auto_sync_enabled: pairedOnce,
              auto_sync_interval_sec: 120,
              device_id: "desktop-pc",
            },
            stored_secrets: {
              keyring_available: true,
              has_passphrase: pairedOnce,
              has_peer_token: pairedOnce,
              has_webdav_creds: false,
              has_s3_creds: false,
            },
            host_pairing: {
              active: false,
              token_hint: null,
              endpoint: null,
              encrypt_aimenc1: true,
              created_at: null,
            },
          }),
        } as Response;
      }

      if (url.includes("/sync/network-endpoints")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            is_loopback_bind: false,
            bind_host: "0.0.0.0",
            port: 18765,
            endpoints: [
              {
                ip: "100.64.0.10",
                label: "Tailscale Mesh (Recommended) — http://100.64.0.10:18765",
                url: "http://100.64.0.10:18765",
                kind: "tailscale",
              },
            ],
          }),
        } as Response;
      }

      if (url.includes("/sync/pairing/create") && method === "POST") {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            invite: {
              pairing_code: sampleCode,
              endpoint: "http://100.64.0.10:18765",
              vault_id: "notes",
              vault_name: "Personal Notes",
              encrypt_aimenc1: true,
              token_hint: "abcd…wxyz",
              created_at: "2026-12-30T09:45:00Z",
            },
            stored_secrets: {
              keyring_available: true,
              has_passphrase: true,
              has_peer_token: false,
              has_webdav_creds: false,
              has_s3_creds: false,
            },
            is_loopback_bind: false,
          }),
        } as Response;
      }

      if (url.includes("/sync/pairing/apply") && method === "POST") {
        pairedOnce = true;
        return {
          ok: true,
          status: 200,
          json: async () => ({
            config: {
              transport: "peer",
              endpoint: "http://100.64.0.10:18765",
              peer_vault_id: "notes",
              bucket: "",
              prefix: "aim-md",
              region: "auto",
              git_remote: "origin",
              git_branch: "main",
              encrypt_aimenc1: true,
              auto_sync_enabled: true,
              auto_sync_interval_sec: 120,
              device_id: "desktop-pc",
            },
            paired_vault_name: "Personal Notes",
            stored_secrets: {
              keyring_available: true,
              has_passphrase: true,
              has_peer_token: true,
              has_webdav_creds: false,
              has_s3_creds: false,
            },
          }),
        } as Response;
      }

      if (url.includes("/sync/run") && method === "POST") {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            transport: "peer",
            pushed: 1,
            pulled: 2,
            merged: 0,
            conflicts: 0,
            encrypted: true,
          }),
        } as Response;
      }

      return { ok: true, status: 200, json: async () => ({}) } as Response;
    });

    const onCompleted = vi.fn();
    render(
      <MatrixScrambleProvider>
        <SyncModal
          open={true}
          vaultId="notes"
          offlineDrafts={[]}
          onClose={() => {}}
          onFlushOfflineQueue={async () => {}}
          onSyncCompleted={onCompleted}
        />
      </MatrixScrambleProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId("generate-invite-btn")).toBeInTheDocument();
    });

    // 1. Click GENERATE INVITE & QR -> renders scannable QR SVG and copyable code
    fireEvent.click(screen.getByTestId("generate-invite-btn"));
    await waitFor(() => {
      expect(screen.getByTestId("generated-invite-box")).toBeInTheDocument();
      expect(screen.getByTestId("pairing-qr-svg")).toBeInTheDocument();
      expect(screen.getByLabelText("Generated Pairing Code")).toHaveValue(sampleCode);
    });

    // 2. Paste code + passphrase into Card 1 and click PAIR & SYNC NOW
    fireEvent.change(screen.getByPlaceholderText(/Paste aimpair1:/i), {
      target: { value: sampleCode },
    });
    fireEvent.click(screen.getByTestId("easy-pair-submit-btn"));

    await waitFor(() => {
      expect(screen.getByTestId("sync-receipt")).toBeInTheDocument();
      expect(screen.getByTestId("keyring-saved-badge")).toHaveTextContent("OS KEYRING UNLOCKED");
      expect(onCompleted).toHaveBeenCalled();
    });

    // 3. Power-user tab remains 1 click away with all 4 transports
    fireEvent.click(screen.getByText(/POWER USER/i));
    expect(screen.getByText(/WEBDAV \(NAS \/ NEXTCLOUD\)/i)).toBeInTheDocument();
    expect(screen.getByText(/S3 \/ CLOUDFLARE R2/i)).toBeInTheDocument();
    expect(screen.getByText(/GIT REPOSITORY/i)).toBeInTheDocument();
  });
});
