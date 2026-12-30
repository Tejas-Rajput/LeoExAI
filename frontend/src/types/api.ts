import type { components } from './api.generated';

type Schemas = components['schemas'];
export type User = Schemas['UserOut'];
export type Chat = Schemas['ChatOut'];
export type ChatDetail = Schemas['ChatDetail'];
export type Message = Schemas['MessageOut'];
export type Citation = Schemas['Citation'];
export type AskRequest = Schemas['AskRequest'];

export type AnswerEvent =
  | { type: 'start'; message: Message }
  | { type: 'status'; text: string }
  | { type: 'delta'; text: string }
  | { type: 'citation'; citation: Citation }
  | { type: 'done'; message: Message; tokens_used: number; token_limit: number }
  | { type: 'error'; code: string; message: string };
