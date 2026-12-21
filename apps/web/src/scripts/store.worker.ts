// Runs inside the Python worker, before stlite. It gives Python a small, typed door to IndexedDB,
// because the CSP (no 'unsafe-eval') stops Python from running JavaScript of its own.
// Everything crosses the border as JSON text, so no live JavaScript objects reach Python.

const DATABASE = 'qa-workbench';
const STORE = 'items';

/** Opens the database. Without `create`, a missing database stays missing and the result is null. */
const openDatabase = (create: boolean): Promise<IDBDatabase | null> =>
  new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE, 1);
    let missing = false;
    request.onupgradeneeded = () => {
      if (create) {
        request.result.createObjectStore(STORE, { keyPath: 'id' });
      } else {
        missing = true;
        request.transaction?.abort();
      }
    };
    request.onsuccess = () => {
      const database = request.result;
      // Lets another tab delete everything while this one is open.
      database.onversionchange = () => database.close();
      resolve(database);
    };
    request.onerror = (event) => {
      event.preventDefault(); // an aborted upgrade is expected, so Firefox must not log it
      if (missing) resolve(null);
      else reject(request.error);
    };
  });

/** Runs one action in a transaction and waits until the browser has saved all of it, or none of it. */
async function transact<T>(
  mode: IDBTransactionMode,
  action: (store: IDBObjectStore) => IDBRequest<T> | undefined,
  create = false,
): Promise<T | undefined> {
  const database = await openDatabase(create);
  if (!database) return undefined;
  try {
    return await new Promise<T | undefined>((resolve, reject) => {
      const transaction = database.transaction(STORE, mode);
      const request = action(transaction.objectStore(STORE));
      transaction.oncomplete = () => resolve(request?.result);
      transaction.onabort = () => reject(transaction.error);
    });
  } finally {
    database.close();
  }
}

const store = {
  list: async (): Promise<string> => JSON.stringify((await transact('readonly', (items) => items.getAll())) ?? []),
  /** Saves a list of items together. The answer is false when the browser has no space left. */
  put: async (list: string): Promise<boolean> => {
    const save = (items: IDBObjectStore) => (JSON.parse(list) as unknown[]).map((item) => items.put(item)).at(-1);
    try {
      await transact('readwrite', save, true);
      return true;
    } catch (error) {
      if (error instanceof DOMException && error.name === 'QuotaExceededError') return false;
      throw error;
    }
  },
  remove: async (id: string): Promise<void> => {
    await transact('readwrite', (items) => items.delete(id));
  },
  /** Empties and deletes the database, then tells every open app page to stop and clear its settings. */
  deleteAll: async (): Promise<void> => {
    await transact('readwrite', (items) => items.clear());
    await new Promise<void>((resolve, reject) => {
      const request = indexedDB.deleteDatabase(DATABASE);
      request.onsuccess = () => resolve();
      request.onerror = () => reject(request.error);
    });
    const channel = new BroadcastChannel(DATABASE);
    channel.postMessage('data-deleted');
    channel.close();
  },
};

Object.assign(globalThis, { qaWorkbenchStore: store });
