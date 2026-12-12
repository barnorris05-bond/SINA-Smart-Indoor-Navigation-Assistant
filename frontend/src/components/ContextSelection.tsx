import React from 'react';
import { SCENARIOS, type Controls, type DepthProvider, type Scenario } from '../types/notch';
import { Volume2, VolumeX } from 'lucide-react';
import { GlassTabs } from './liquid-glass';

interface Props {
  controls: Controls;
  onChange: (patch: Partial<Controls>) => void;
  live: boolean;
  isExternalSource: boolean;
  sourceLabel?: string | null;
}

const pretty = (s: string) => s.replace(/_/g, ' ');
const PROVIDERS: DepthProvider[] = ['mock', 'monocular', 'oak'];
const PROVIDER_OPTIONS = PROVIDERS.map((provider) => ({
  value: provider,
  label: `depth: ${provider}`,
  'aria-label':
    provider === 'oak'
      ? 'OAK-D stereo depth'
      : provider === 'monocular'
        ? 'Monocular metric depth'
        : 'Mock synthetic depth',
}));

export const ContextSelection: React.FC<Props> = ({ controls, onChange, live, isExternalSource, sourceLabel }) => (
  <div className="sina-context">
    <div className="sina-section-label">Scenario{live && !isExternalSource ? ' (sent to backend)' : ''}</div>
    {isExternalSource ? (
      <div className="sina-external-label">{sourceLabel ?? 'External source'}</div>
    ) : (
      <div className="sina-chips">
        {SCENARIOS.map((s: Scenario) => (
          <button
            key={s}
            className={`sina-chip ${controls.scenario === s ? 'active' : ''}`}
            onClick={() => onChange({ scenario: s })}
          >
            {pretty(s)}
          </button>
        ))}
      </div>
    )}
    <div className="sina-context-row">
      <div style={{ flex: 1, minWidth: 0 }}>
        {isExternalSource ? (
          <span className="sina-external-label">depth: {controls.depth_provider}</span>
        ) : (
          <GlassTabs<DepthProvider>
            options={PROVIDER_OPTIONS}
            value={controls.depth_provider}
            onValueChange={(provider) => onChange({ depth_provider: provider })}
            aria-label="Depth provider"
            size="sm"
            className="w-full justify-center"
          />
        )}
      </div>
      <button
        className={`micro-pill-btn ${controls.audio_muted ? 'sina-muted' : ''}`}
        onClick={() => onChange({ audio_muted: !controls.audio_muted })}
        title="Toggle audio alerts (M)"
      >
        {controls.audio_muted ? <VolumeX className="w-3.5 h-3.5" /> : <Volume2 className="w-3.5 h-3.5" />}
        <span>{controls.audio_muted ? 'Muted' : 'Audio'}</span>
      </button>
    </div>
  </div>
);
