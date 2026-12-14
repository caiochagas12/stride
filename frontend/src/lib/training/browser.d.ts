interface Document {
  modelContext?: {
    registerTool(
      tool: {
        name: string;
        description: string;
        inputSchema: object;
        annotations: { readOnlyHint: boolean };
        execute(input: unknown): Promise<unknown>;
      },
      options: { signal: AbortSignal },
    ): unknown;
  };
}
