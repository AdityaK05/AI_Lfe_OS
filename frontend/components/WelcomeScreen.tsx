"use client";

interface WelcomeScreenProps {
  onSuggestion: (text: string) => void;
  disabled?: boolean;
}

const SUGGESTIONS = ["Help me plan my day", "What are my open tasks?", "Draft an email"];

export default function WelcomeScreen({ onSuggestion, disabled }: WelcomeScreenProps) {
  return (
    <div className="flex flex-col items-start gap-3">
      <h2 className="text-lg">Start a conversation</h2>
      <p className="text-sm text-secondary">The server keeps no chat history. Reloading this page clears it.</p>
      <ul className="flex flex-wrap gap-2">
        {SUGGESTIONS.map((suggestion) => (
          <li key={suggestion}>
            <button
              type="button"
              className="btn btn-secondary"
              disabled={disabled}
              onClick={() => onSuggestion(suggestion)}
            >
              {suggestion}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
