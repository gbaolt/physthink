import { LazyChartAreaInteractive } from '@/modules/admin/chart-area-interactive-lazy';
import { SectionCards } from '@/modules/admin/section-cards';

export default function Page() {
  return (
    <>
      <SectionCards />
      <LazyChartAreaInteractive />
    </>
  );
}
