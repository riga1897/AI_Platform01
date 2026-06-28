export interface Product {
  id: string;
  name: string;
  description: string;
  price: number;
  category: string;
  image: string;
  features: string[];
}

export const products: Product[] = [
  {
    id: "p1",
    name: "Minimalist Smartwatch",
    description: "A sleek, minimally designed smartwatch that tracks your health and connects seamlessly to your phone.",
    price: 199.99,
    category: "Electronics",
    image: "https://images.unsplash.com/photo-1546868871-7041f2a55e12?auto=format&fit=crop&q=80&w=800",
    features: ["Heart rate monitor", "7-day battery", "Water resistant"]
  },
  {
    id: "p2",
    name: "Noise-Cancelling Headphones",
    description: "Premium over-ear headphones with active noise cancellation for immersive audio.",
    price: 249.50,
    category: "Electronics",
    image: "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&q=80&w=800",
    features: ["Active Noise Cancellation", "Bluetooth 5.0", "30-hour battery"]
  },
  {
    id: "p3",
    name: "Ergonomic Office Chair",
    description: "Supportive and breathable mesh chair designed for long hours of comfortable work.",
    price: 329.00,
    category: "Furniture",
    image: "https://images.unsplash.com/photo-1592078615290-033ee584e267?auto=format&fit=crop&q=80&w=800",
    features: ["Lumbar support", "Adjustable height", "Breathable mesh"]
  },
  {
    id: "p4",
    name: "Ceramic Coffee Mug",
    description: "Handcrafted ceramic mug that keeps your coffee warm and looks beautiful on your desk.",
    price: 24.00,
    category: "Home",
    image: "https://images.unsplash.com/photo-1514228742587-6b1558fcca3d?auto=format&fit=crop&q=80&w=800",
    features: ["Microwave safe", "Dishwasher safe", "Hand-painted"]
  },
  {
    id: "p5",
    name: "Premium Leather Backpack",
    description: "Durable and stylish leather backpack with a laptop sleeve and secure compartments.",
    price: 150.00,
    category: "Accessories",
    image: "https://images.unsplash.com/photo-1548036328-c9fa89d128fa?auto=format&fit=crop&q=80&w=800",
    features: ["Genuine leather", "15-inch laptop sleeve", "Water resistant"]
  },
  {
    id: "p6",
    name: "Mechanical Keyboard",
    description: "Tactile and responsive mechanical keyboard for typing enthusiasts and gamers.",
    price: 120.00,
    category: "Electronics",
    image: "https://images.unsplash.com/photo-1595225476474-87563907a212?auto=format&fit=crop&q=80&w=800",
    features: ["Cherry MX keys", "RGB backlighting", "Aluminum frame"]
  }
];
