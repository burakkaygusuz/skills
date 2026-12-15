export interface RefreshTokenRecord {
  tokenId: string;
  userId: string;
  familyId: string;
  expiresAt: number;
  used: boolean;
}

export interface TokenStore {
  find(tokenId: string): Promise<RefreshTokenRecord | null>;
  save(record: RefreshTokenRecord): Promise<void>;
  markUsed(tokenId: string): Promise<void>;
  revokeFamily(familyId: string): Promise<void>;
}

export interface RotateResult {
  status: number;
  refreshToken?: string;
  error?: string;
}

export async function rotateRefreshToken(
  tokenId: string,
  store: TokenStore,
  issueTokenId: () => string,
  now = Date.now(),
): Promise<RotateResult> {
  try {
    const existing = await store.find(tokenId);
    if (!existing) {
      return { status: 401, error: "Invalid refresh token" };
    }
    if (existing.expiresAt <= now) {
      return { status: 401, error: "Refresh token expired" };
    }

    const nextTokenId = issueTokenId();
    await store.save({
      tokenId: nextTokenId,
      userId: existing.userId,
      familyId: existing.familyId,
      expiresAt: now + 7 * 24 * 60 * 60 * 1000,
      used: false,
    });

    if (existing.used) {
      return { status: 401, error: "Refresh token already used" };
    }

    await store.markUsed(existing.tokenId);
    return { status: 200, refreshToken: nextTokenId };
  } catch (err) {
    return { status: 500, error: `Token store failure: ${String(err)}` };
  }
}
