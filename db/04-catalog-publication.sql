-- EU publishes the product catalogue, other regions subscribe (read-only copies)
CREATE PUBLICATION catalog FOR TABLE products, reviews;
