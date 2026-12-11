import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { lookupApi } from '@/api/devices';

export function useDict(dictType: string) {
  const query = useQuery({
    queryKey: ['dict', dictType],
    queryFn: () => lookupApi.getDictByType(dictType),
    staleTime: 5 * 60 * 1000,
  });

  const items = query.data || [];

  const options = useMemo(
    () =>
      items.map((item) => ({
        label: item.dict_label,
        value: item.dict_code,
        color: item.tag_color || undefined,
        extraMeta: item.extra_meta,
      })),
    [items],
  );

  const labelMap = useMemo(() => {
    const map: Record<string, string> = {};
    for (const item of items) {
      map[item.dict_code] = item.dict_label;
    }
    return map;
  }, [items]);

  const colorMap = useMemo(() => {
    const map: Record<string, string> = {};
    for (const item of items) {
      if (item.tag_color) {
        map[item.dict_code] = item.tag_color;
      }
    }
    return map;
  }, [items]);

  return {
    items,
    options,
    labelMap,
    colorMap,
    isLoading: query.isLoading,
  };
}
