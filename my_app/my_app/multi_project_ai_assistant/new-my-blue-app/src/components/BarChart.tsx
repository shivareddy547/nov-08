import React from 'react';

const sampleProducts = [
  { name: 'Product A', sales: 120 },
  { name: 'Product B', sales: 190 },
  { name: 'Product C', sales: 80 },
  { name: 'Product D', sales: 150 },
  { name: 'Product E', sales: 210 },
  { name: 'Product F', sales: 170 },
  { name: 'Product G', sales: 90 },
  { name: 'Product H', sales: 140 },
  { name: 'Product I', sales: 200 },
  { name: 'Product J', sales: 110 },
];

const BarChart: React.FC = () => {
  const maxSales = Math.max(...sampleProducts.map(p => p.sales));

  return (
    <div className="w-full max-w-4xl p-4 bg-white rounded-lg shadow-md">
      <h2 className="text-2xl font-semibold text-primary mb-6 text-center">Top 10 Products Sales</h2>
      <div className="space-y-4">
        {sampleProducts.map((product) => (
          <div key={product.name} className="flex items-center">
            <div className="w-24 text-sm font-medium text-gray-700">{product.name}</div>
            <div className="flex-1 mx-4">
              <div className="w-full bg-gray-200 rounded-full h-6">
                <div
                  className="bg-blue-500 h-6 rounded-full flex items-center justify-end pr-2"
                  style={{ width: `${(product.sales / maxSales) * 100}%` }}
                >
                  <span className="text-xs text-white font-semibold">{product.sales}</span>
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default BarChart;
