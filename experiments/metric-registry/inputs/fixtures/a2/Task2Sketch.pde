// Synthetic connector fixture A, revision 2. No real student data.
int[] positions = {20, 50, 80};
void setup() {
  size(400, 300);
}
void draw() {
  background(20);
  for (int index = 0; index < positions.length; index++) {
    if (positions[index] > 0) {
      ellipse(positions[index], mouseY, 20, 20);
    }
  }
}
