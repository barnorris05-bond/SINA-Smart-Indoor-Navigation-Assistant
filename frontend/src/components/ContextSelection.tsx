import React from 'react';
import { SCENARIOS, type Controls, type DepthProvider, type Scenario } from '../types/notch';
import { Volume2, VolumeX } from 'lucide-react';

interface Props {
  controls: Controls;
  onChange: (patch: Partial<Controls>) => void;
  live: boolean;
  isExternalSource: boolean;
  sourceLabel?: string | null;
}

const pretty = (s: string) => s.replace(/_/g, ' ');
const PROVIDERS: DepthProvider[] = ['mock', 'monocular', 'oak'];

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
      <div className="mode-segmented-bar" style={{ flex: 1 }}>
        {PROVIDERS.map((p) => (
          <button
            key={p}
            disabled={isExternalSource}
            style={isExternalSource ? { opacity: 0.4, cursor: 'not-allowed' } : undefined}
            className={`mode-tab ${controls.depth_provider === p ? 'active' : ''}`}
            onClick={() => !isExternalSource && onChange({ depth_provider: p })}
            title={p === 'oak' ? 'OAK-D stereo depth' : p === 'monocular' ? 'Monocular metric depth' : 'Mock synthetic depth'}
          >
            <span>depth: {p}</span>
          </button>
        ))}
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
