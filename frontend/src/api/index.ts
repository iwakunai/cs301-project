import { createContext, useContext } from 'react';
import { ApiClient } from './types';
import { httpApiClient } from './httpClient';
export const ApiContext = createContext<ApiClient>(httpApiClient);
export function useApi(): ApiClient { return useContext(ApiContext); }
