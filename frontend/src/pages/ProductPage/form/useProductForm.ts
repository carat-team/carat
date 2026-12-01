import { useForm } from 'react-hook-form';
import { attributesToForm } from './attributes';
import type { ProductFormValues } from './types';

export const useProductForm = () =>
  useForm<ProductFormValues>({
    defaultValues: attributesToForm({}),
    // Preserve field values when a step unmounts.
    shouldUnregister: false,
  });
