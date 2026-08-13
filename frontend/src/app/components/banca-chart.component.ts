import { Component, ElementRef, Input, OnChanges, OnDestroy, ViewChild } from '@angular/core';
import { Chart, ChartConfiguration, TooltipItem } from 'chart.js';

@Component({
  selector: 'app-banca-chart',
  standalone: true,
  template: `<div class="banca-chart-wrap"><canvas #chart></canvas></div>`,
  styles: [`
    .banca-chart-wrap { position: relative; height: 260px; width: 100%; }
  `]
})
export class BancaChartComponent implements OnChanges, OnDestroy {
  @Input() pontos: { rotulo: string; saldo: number }[] = [];
  @ViewChild('chart', { static: true }) canvas!: ElementRef<HTMLCanvasElement>;

  private chart: Chart | null = null;

  ngOnChanges() {
    this.atualizar();
  }

  ngOnDestroy() {
    this.chart?.destroy();
    this.chart = null;
  }

  ngAfterViewInit() {
    this.criarGrafico();
  }

  private criarGrafico() {
    const config: ChartConfiguration = {
      type: 'line',
      data: {
        labels: [],
        datasets: [{
          label: 'Banca (R$)',
          data: [],
          borderColor: '#00e676',
          backgroundColor: 'rgba(0, 230, 118, 0.12)',
          fill: true,
          tension: 0.35,
          borderWidth: 2,
          pointBackgroundColor: '#ffd54f',
          pointBorderColor: '#1a1a2e',
          pointRadius: 4,
          pointHoverRadius: 6
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (item: TooltipItem<keyof import('chart.js').ChartTypeRegistry>) => {
                const valor = Number(item.raw);
                return `Saldo: R$ ${valor.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
              }
            }
          }
        },
        scales: {
          x: {
            ticks: { color: '#9e9e9e', maxRotation: 0 },
            grid: { color: 'rgba(255,255,255,0.06)' }
          },
          y: {
            ticks: {
              color: '#9e9e9e',
              callback: (value) => `R$ ${Number(value).toLocaleString('pt-BR', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}`
            },
            grid: { color: 'rgba(255,255,255,0.06)' }
          }
        }
      }
    };
    this.chart = new Chart(this.canvas.nativeElement, config);
    this.atualizar();
  }

  private atualizar() {
    if (!this.chart) return;
    this.chart.data.labels = this.pontos.map(p => p.rotulo);
    this.chart.data.datasets[0].data = this.pontos.map(p => p.saldo);
    this.chart.update();
  }
}
