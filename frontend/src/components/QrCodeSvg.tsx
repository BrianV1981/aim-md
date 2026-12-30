import React, { useMemo } from "react";

/**
 * Pure-TypeScript zero-dependency ISO/IEC 18004 QR Code SVG renderer
 * (Byte mode, Error Correction Level L, Versions 1–12 up to 367 UTF-8 bytes).
 * Zero external network calls and zero third-party npm packages.
 */

interface VersionSpec {
  totalCodewords: number;
  ecPerBlock: number;
  g1Blocks: number;
  g1DataCw: number;
  g2Blocks: number;
  g2DataCw: number;
  align: number[];
}

const VERSION_L_SPECS: Record<number, VersionSpec> = {
  1: { totalCodewords: 26, ecPerBlock: 7, g1Blocks: 1, g1DataCw: 19, g2Blocks: 0, g2DataCw: 0, align: [] },
  2: { totalCodewords: 44, ecPerBlock: 10, g1Blocks: 1, g1DataCw: 34, g2Blocks: 0, g2DataCw: 0, align: [6, 18] },
  3: { totalCodewords: 70, ecPerBlock: 15, g1Blocks: 1, g1DataCw: 55, g2Blocks: 0, g2DataCw: 0, align: [6, 22] },
  4: { totalCodewords: 100, ecPerBlock: 20, g1Blocks: 1, g1DataCw: 80, g2Blocks: 0, g2DataCw: 0, align: [6, 26] },
  5: { totalCodewords: 134, ecPerBlock: 26, g1Blocks: 1, g1DataCw: 108, g2Blocks: 0, g2DataCw: 0, align: [6, 30] },
  6: { totalCodewords: 172, ecPerBlock: 18, g1Blocks: 2, g1DataCw: 68, g2Blocks: 0, g2DataCw: 0, align: [6, 34] },
  7: { totalCodewords: 196, ecPerBlock: 20, g1Blocks: 2, g1DataCw: 78, g2Blocks: 0, g2DataCw: 0, align: [6, 22, 38] },
  8: { totalCodewords: 242, ecPerBlock: 24, g1Blocks: 2, g1DataCw: 97, g2Blocks: 0, g2DataCw: 0, align: [6, 24, 42] },
  9: { totalCodewords: 292, ecPerBlock: 30, g1Blocks: 2, g1DataCw: 116, g2Blocks: 0, g2DataCw: 0, align: [6, 26, 46] },
  10: { totalCodewords: 346, ecPerBlock: 18, g1Blocks: 2, g1DataCw: 68, g2Blocks: 2, g2DataCw: 69, align: [6, 28, 50] },
  11: { totalCodewords: 404, ecPerBlock: 20, g1Blocks: 4, g1DataCw: 81, g2Blocks: 0, g2DataCw: 0, align: [6, 30, 54] },
  12: { totalCodewords: 466, ecPerBlock: 24, g1Blocks: 2, g1DataCw: 92, g2Blocks: 2, g2DataCw: 93, align: [6, 32, 58] },
};

const GF_EXP = new Uint8Array(512);
const GF_LOG = new Uint8Array(256);
(() => {
  let x = 1;
  for (let i = 0; i < 255; i++) {
    GF_EXP[i] = x;
    GF_LOG[x] = i;
    x <<= 1;
    if (x & 0x100) x ^= 0x11d;
  }
  for (let i = 255; i < 512; i++) {
    GF_EXP[i] = GF_EXP[i - 255];
  }
})();

function gfMul(a: number, b: number): number {
  if (a === 0 || b === 0) return 0;
  return GF_EXP[GF_LOG[a] + GF_LOG[b]];
}

function rsGeneratorPoly(degree: number): Uint8Array {
  let poly = new Uint8Array([1]);
  for (let i = 0; i < degree; i++) {
    const next = new Uint8Array(poly.length + 1);
    const root = GF_EXP[i];
    for (let j = 0; j < poly.length; j++) {
      next[j] ^= poly[j];
      next[j + 1] ^= gfMul(poly[j], root);
    }
    poly = next;
  }
  return poly;
}

function rsRemainder(data: Uint8Array, ecLen: number): Uint8Array {
  const gen = rsGeneratorPoly(ecLen);
  const rem = new Uint8Array(ecLen);
  for (let i = 0; i < data.length; i++) {
    const factor = data[i] ^ rem[0];
    rem.copyWithin(0, 1);
    rem[ecLen - 1] = 0;
    for (let j = 0; j < ecLen; j++) {
      rem[j] ^= gfMul(gen[j + 1], factor);
    }
  }
  return rem;
}

export function encodeQrMatrix(text: string): boolean[][] | null {
  const payload = new TextEncoder().encode(text);
  let version = 0;
  for (let v = 1; v <= 12; v++) {
    const spec = VERSION_L_SPECS[v];
    const dataCapBytes = spec.g1Blocks * spec.g1DataCw + spec.g2Blocks * spec.g2DataCw;
    const headerBits = 4 + (v <= 9 ? 8 : 16);
    if (headerBits + payload.length * 8 <= dataCapBytes * 8) {
      version = v;
      break;
    }
  }
  if (version === 0) return null;

  const spec = VERSION_L_SPECS[version];
  const totalDataCw = spec.g1Blocks * spec.g1DataCw + spec.g2Blocks * spec.g2DataCw;
  const bits: number[] = [];
  const pushBits = (val: number, len: number) => {
    for (let i = len - 1; i >= 0; i--) bits.push((val >>> i) & 1);
  };

  pushBits(0b0100, 4); // Byte mode
  pushBits(payload.length, version <= 9 ? 8 : 16);
  for (const b of payload) pushBits(b, 8);

  const maxDataBits = totalDataCw * 8;
  const termLen = Math.min(4, maxDataBits - bits.length);
  pushBits(0, termLen);
  while (bits.length % 8 !== 0) bits.push(0);

  const dataBytes = new Uint8Array(totalDataCw);
  const filledBytes = bits.length / 8;
  for (let i = 0; i < filledBytes; i++) {
    let byte = 0;
    for (let bit = 0; bit < 8; bit++) byte = (byte << 1) | bits[i * 8 + bit];
    dataBytes[i] = byte;
  }
  const padSeq = [0xec, 0x11];
  for (let i = filledBytes; i < totalDataCw; i++) {
    dataBytes[i] = padSeq[(i - filledBytes) % 2];
  }

  // Split into RS blocks & interleave
  const dataBlocks: Uint8Array[] = [];
  const ecBlocks: Uint8Array[] = [];
  let offset = 0;
  const totalBlocks = spec.g1Blocks + spec.g2Blocks;
  for (let b = 0; b < totalBlocks; b++) {
    const cwLen = b < spec.g1Blocks ? spec.g1DataCw : spec.g2DataCw;
    const slice = dataBytes.slice(offset, offset + cwLen);
    offset += cwLen;
    dataBlocks.push(slice);
    ecBlocks.push(rsRemainder(slice, spec.ecPerBlock));
  }

  const finalCodewords: number[] = [];
  const maxBlockLen = Math.max(spec.g1DataCw, spec.g2DataCw);
  for (let i = 0; i < maxBlockLen; i++) {
    for (const blk of dataBlocks) {
      if (i < blk.length) finalCodewords.push(blk[i]);
    }
  }
  for (let i = 0; i < spec.ecPerBlock; i++) {
    for (const ec of ecBlocks) {
      finalCodewords.push(ec[i]);
    }
  }

  const size = version * 4 + 17;
  const modules: boolean[][] = Array.from({ length: size }, () => Array(size).fill(false));
  const isFunc: boolean[][] = Array.from({ length: size }, () => Array(size).fill(false));

  const setFunc = (r: number, c: number, dark: boolean) => {
    if (r >= 0 && r < size && c >= 0 && c < size) {
      modules[r][c] = dark;
      isFunc[r][c] = true;
    }
  };

  const drawFinder = (topR: number, leftC: number) => {
    for (let dr = -1; dr <= 7; dr++) {
      for (let dc = -1; dc <= 7; dc++) {
        const inside7 = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6;
        const dark =
          inside7 &&
          (dr === 0 || dr === 6 || dc === 0 || dc === 6 || (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4));
        setFunc(topR + dr, leftC + dc, dark);
      }
    }
  };
  drawFinder(0, 0);
  drawFinder(0, size - 7);
  drawFinder(size - 7, 0);

  // Timing patterns
  for (let i = 8; i < size - 8; i++) {
    setFunc(6, i, i % 2 === 0);
    setFunc(i, 6, i % 2 === 0);
  }

  // Alignment patterns
  const coords = spec.align;
  for (let i = 0; i < coords.length; i++) {
    for (let j = 0; j < coords.length; j++) {
      if (
        (i === 0 && j === 0) ||
        (i === 0 && j === coords.length - 1) ||
        (i === coords.length - 1 && j === 0)
      ) {
        continue;
      }
      const cr = coords[i];
      const cc = coords[j];
      for (let dr = -2; dr <= 2; dr++) {
        for (let dc = -2; dc <= 2; dc++) {
          setFunc(cr + dr, cc + dc, Math.max(Math.abs(dr), Math.abs(dc)) !== 1);
        }
      }
    }
  }

  // Reserve format info & dark module
  for (let i = 0; i <= 8; i++) {
    if (i !== 6) {
      setFunc(8, i, false);
      setFunc(i, 8, false);
    }
  }
  for (let i = 0; i < 8; i++) {
    setFunc(8, size - 1 - i, false);
    setFunc(size - 1 - i, 8, false);
  }
  setFunc(4 * version + 9, 8, true);

  // Version info (Versions >= 7)
  if (version >= 7) {
    let rem = version;
    for (let i = 0; i < 12; i++) rem = (rem << 1) ^ ((rem >>> 11) * 0x1f25);
    const verBits = (version << 12) | rem;
    for (let i = 0; i < 18; i++) {
      const bit = ((verBits >>> i) & 1) !== 0;
      const a = size - 11 + (i % 3);
      const b = Math.floor(i / 3);
      setFunc(b, a, bit);
      setFunc(a, b, bit);
    }
  }

  // Zigzag codeword placement (Mask 0: (r + c) % 2 === 0)
  let bitIdx = 0;
  const totalStreamBits = finalCodewords.length * 8;
  for (let right = size - 1; right >= 1; right -= 2) {
    if (right === 6) right = 5;
    for (let vert = 0; vert < size; vert++) {
      const upward = ((right + 1) & 2) === 0;
      const r = upward ? size - 1 - vert : vert;
      for (let j = 0; j < 2; j++) {
        const c = right - j;
        if (!isFunc[r][c]) {
          let dark = false;
          if (bitIdx < totalStreamBits) {
            const cw = finalCodewords[bitIdx >>> 3];
            dark = ((cw >>> (7 - (bitIdx & 7))) & 1) !== 0;
            bitIdx++;
          }
          if ((r + c) % 2 === 0) dark = !dark;
          modules[r][c] = dark;
        }
      }
    }
  }

  // Format information for EC Level L (01) & Mask 0 (000) -> data = 0b01000 = 8
  const fmtData = (0b01 << 3) | 0;
  let fmtRem = fmtData;
  for (let i = 0; i < 10; i++) fmtRem = (fmtRem << 1) ^ ((fmtRem >>> 9) * 0x537);
  const fmtBits = ((fmtData << 10) | fmtRem) ^ 0x5412;
  const getFmtBit = (i: number) => ((fmtBits >>> i) & 1) !== 0;

  for (let i = 0; i <= 5; i++) modules[8][i] = getFmtBit(i);
  modules[8][7] = getFmtBit(6);
  modules[8][8] = getFmtBit(7);
  modules[7][8] = getFmtBit(8);
  for (let i = 9; i < 15; i++) modules[14 - i][8] = getFmtBit(i);

  for (let i = 0; i < 8; i++) modules[8][size - 1 - i] = getFmtBit(i);
  for (let i = 8; i < 15; i++) modules[size - 15 + i][8] = getFmtBit(i);
  modules[size - 8][8] = true;

  return modules;
}

export const QrCodeSvg: React.FC<{ value: string; pixelSize?: number }> = ({
  value,
  pixelSize = 168,
}) => {
  const matrix = useMemo(() => encodeQrMatrix(value), [value]);
  if (!matrix) return null;
  const n = matrix.length;
  const quiet = 3;
  const viewSize = n + quiet * 2;

  let pathD = "";
  for (let r = 0; r < n; r++) {
    for (let c = 0; c < n; c++) {
      if (matrix[r][c]) {
        pathD += `M${c + quiet},${r + quiet}h1v1h-1z`;
      }
    }
  }

  return (
    <svg
      width={pixelSize}
      height={pixelSize}
      viewBox={`0 0 ${viewSize} ${viewSize}`}
      shapeRendering="crispEdges"
      role="img"
      aria-label="Device Pairing QR Code"
      data-testid="pairing-qr-svg"
      style={{
        borderRadius: 10,
        border: "1px solid var(--aim-accent)",
        background: "#ffffff",
        flexShrink: 0,
      }}
    >
      <rect width={viewSize} height={viewSize} fill="#ffffff" />
      <path d={pathD} fill="#050807" />
    </svg>
  );
};
