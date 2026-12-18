import type { Schema } from '../resource';

export const handler: Schema['summarize']['functionHandler'] = async (event) => {
  const { text } = event.arguments;

  // Replace with Amazon Bedrock InvokeModel call in production
  const trimmed = text.trim();
  const summary = trimmed.length > 80 ? `${trimmed.slice(0, 80)}...` : trimmed;
  return summary;
};
