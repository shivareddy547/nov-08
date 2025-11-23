import React from 'react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend } from 'recharts';

interface Product {
  id: number;
  name: string;
  sales: number;
}

const data: Product[] = [
  { id: 1, name: 'Product A', sales: 240 },
  { id: 2, name: 'Product B', sales: 139},
  { id: 3, name: 'Product C', sales: 980},
  { id: 4, name: 'Product D', sales: 200},
  { id: 5, name: 'Product E', sales: 500},
  { id: 6, name: 'Product F', sales: 300},
  { id: 7, name: 'Product G', sales: 400},
  { id: 8, name: 'Product H', sales: 700},
  { id: 9, name: 'Product I', sales: 600},
  { id: 10, name: 'Product J', sales: 800}
];

const Home: React.FC = () => {
  return (
    <div className="flex flex-col items-center justify-center h-full p-4">
      <h1 className="text-4xl font-bold text-primary mb-4">Welcome to Blue Themed App</h1>
      <p className="text-lg text-gray-700 mb-8">This is the Home page built with React + TypeScript + Tailwind CSS.</p>
      <div className="w-full max-w-3xl">
        <BarChart
          width={700}
          height={400}
          data={data}
          margin={{
            top: 20, right: 30, left: 20, bottom: 5,
          }}
        >
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="name" />
          <YAxis />
          <Tooltip />
          <Legend />
          <Bar dataKey="sales" fill="#3B82F6" />
        </BarChart>
      </div>
    </div>
  );
};

export default Home;
