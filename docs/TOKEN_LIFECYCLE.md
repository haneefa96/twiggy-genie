# Token Lifecycle Documentation

## Token Format

Tokens are cryptographically random 256-bit opaque strings:
- Generated using `secrets.token_hex(32)` (64 hex characters)
- No semantic meaning (not JWT, no encoded claims)
- Single-use pattern: returned once, then stored as hash

## Storage

- **Plaintext**: Returned only once at creation, never stored
- **Hash**: SHA-256 hash stored in `APIToken.token_hash`
- **Database**: Never stores plaintext, only hash

## Token States

| State | Description |
|-------|-------------|
| Active | Token created, not expired, not revoked |
| Expired | Current time > `expires_at` |
| Revoked | `revoked_at` is not null |

## Verification Flow

```
Client sends: Bearer <token>
Server:
  1. Hash token with SHA-256
  2. Look up in database by hash
  3. Check if revoked (revoked_at != NULL)
  4. Check if expired (now > expires_at)
  5. If all checks pass, return user
```

## Token Expiry

- **Regular tokens**: `TOKEN_EXPIRE_HOURS` (default: 24 hours)
- **Eval tokens**: `EVAL_TOKEN_EXPIRE_MINUTES` (default: 5 minutes)

## Token Revocation

### Manual Revocation
- User revokes specific token via `DELETE /api/tokens/{id}`
- System revokes all tokens via `POST /api/auth/logout`

### Automatic Expiry
- Tokens expire at `expires_at` timestamp
- Expired tokens are automatically rejected

## Security Notes

### No Token Rotation
- Tokens remain valid until expiry or manual revocation
- This is acceptable for opaque tokens (cannot decode without DB lookup)
- For production with high security requirements, consider implementing token rotation

### Token Theft
- If a token is stolen, it can be used until expiry or revocation
- Recommended: Short token expiry for eval/token-only workflows
- Recommendation: Implement rate limiting on login/signup endpoints

### Logout
- `POST /api/auth/logout` revokes ALL user tokens
- This ensures clean session termination

## Testing

- `test_expired_token_rejected`: Verifies expired tokens are rejected
- `test_revoked_token_rejected`: Verifies revoked tokens are rejected
- `test_invalid_token_rejected`: Verifies invalid tokens are rejected

## Migration Path

If token rotation is needed in the future:
1. Add `parent_token_id` and `rotation_count` columns to `APIToken`
2. Implement token refresh endpoint
3. Store token parent-child relationship
4. Implement token invalidation on parent change
