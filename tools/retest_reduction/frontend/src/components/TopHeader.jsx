import React from 'react';

const TopHeader = () => {
  return (
    <header
      style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        paddingBottom: '16px',
        marginBottom: '20px',
        borderBottom: '1px solid var(--border-subtle)',
      }}
    >
      <div>
        <div style={{ fontSize: '18px', fontWeight: 700, color: 'var(--text-title)', letterSpacing: '-0.02em' }}>
          ATE Retest-Benefit Prediction AI
        </div>
      </div>
      
      <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
        <div
          style={{
            background: 'var(--accent-primary-subtle)',
            border: '1px solid var(--border-accent)',
            borderRadius: '4px',
            padding: '4px 10px',
            fontSize: '11px',
            fontWeight: 600,
            color: 'var(--accent-primary)',
          }}
        >
          Policy: P ≥ 0.30 → RETEST
        </div>

      </div>
    </header>
  );
};

export default TopHeader;
