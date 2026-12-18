import { type ClientSchema, a, defineData, defineFunction } from '@aws-amplify/backend';

export const summarizeHandler = defineFunction({
  name: 'summarize',
  entry: './summarize/handler.ts',
});

const schema = a.schema({
  Note: a
    .model({
      title: a.string().required(),
      content: a.string().required(),
    })
    .authorization((allow) => [allow.owner()]),

  summarize: a
    .query()
    .arguments({ text: a.string().required() })
    .returns(a.string())
    .authorization((allow) => [allow.authenticated()])
    .handler(a.handler.function(summarizeHandler)),
});

export type Schema = ClientSchema<typeof schema>;

export const data = defineData({
  schema,
  authorizationModes: {
    defaultAuthorizationMode: 'userPool',
  },
});
